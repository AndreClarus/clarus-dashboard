"""Atualiza os dados da dashboard pública a partir do sistema de pós-obra (Supabase).
Sem nome de cliente, telefone ou senha de fechadura."""
import os, re, json, datetime, calendar, psycopg

ARQ = 'index.html'
BRT = datetime.timezone(datetime.timedelta(hours=-3))
agora = datetime.datetime.now(BRT)
hoje = agora.date()

html = open(ARQ, encoding='utf-8').read()
m = re.search(r'(<script id="dashboard-data" type="application/json">)(.*?)(</script>)', html, re.S)
antigo = json.loads(m.group(2))

def pascoa(a):
    b, c = divmod(a, 100); d = (19 * (a % 19) + b - b // 4 - (b - (8 * b + 13) // 25) + 15) % 30
    e = (32 + 2 * (b % 4) + 2 * (c // 4) - d - c % 4) % 7; f = d + e - 7 * ((a % 19 + 11 * d + 22 * e) // 451) + 114
    return datetime.date(a, f // 31, f % 31 + 1)

def feriados(a):
    p = pascoa(a)
    fixos = [(1, 1), (4, 21), (5, 1), (9, 7), (10, 12), (11, 2), (11, 15), (11, 20), (12, 25)]
    return {datetime.date(a, mm, dd) for mm, dd in fixos} | {p - datetime.timedelta(days=48), p - datetime.timedelta(days=47), p - datetime.timedelta(days=2), p + datetime.timedelta(days=60)}

def dias_uteis(chave):
    a, mm = map(int, chave.split('-')); f = feriados(a)
    return sum(1 for d in range(1, calendar.monthrange(a, mm)[1] + 1)
               if datetime.date(a, mm, d).weekday() < 5 and datetime.date(a, mm, d) not in f)

CORTESIA = {'cortesia': 'Cortesia', 'melhoria': 'Melhoria', 'reforma': 'Reforma'}

with psycopg.connect(os.environ['SUPABASE_DB_URL']) as con, con.cursor() as cur:
    cur.execute("select nome from categorias order by id")
    categorias = [r[0] for r in cur.fetchall()]
    cur.execute("select nome, qtd_unidades, data_entrega, fim_garantia from empreendimentos order by (nome <> 'Imóveis terceiro'), data_entrega nulls first, nome")
    obras = cur.fetchall()
    cur.execute("""select to_char(coalesce(mes_referencia, data_conclusao), 'YYYY-MM'), empreendimento, unidade, descricao, solucao,
                          categoria, replace(responsaveis, ' / ', '/'), classificacao, fornecedor
                   from v_chamados where status = 'concluido'
                   order by coalesce(mes_referencia, data_conclusao), codigo""")
    historico = [{
        'mes_key': mk, 'obra': obra, 'apto': ap, 'problema': prob, 'solucao': sol,
        'categoria': cat or 'Outros / Não classificado', 'responsavel': resp,
        'constr_clarus': clas == 'clarus', 'constr_fornecedor': forn if clas == 'fornecedor' else None,
        'cortesia_tipo': CORTESIA.get(clas),
    } for mk, obra, ap, prob, sol, cat, resp, clas, forn in cur.fetchall()]
    cur.execute("""select empreendimento, unidade, data_recebimento, descricao, categoria, coalesce(terceiro, observacao)
                   from v_chamados where status <> 'concluido' order by data_recebimento""")
    aberto = [{
        'obra': obra, 'apto': ap, 'cliente': None, 'data_abertura': dt.isoformat() if dt else None,
        'dias_em_aberto': (hoje - dt).days if dt else None, 'ocorrencia': oc,
        'categoria': cat or 'Outros / Não classificado', 'responsavel_obs': obs,
    } for obra, ap, dt, oc, cat, obs in cur.fetchall()]

dias = dict(antigo.get('dias_trabalhados_por_mes', {}))
for h in historico:
    dias.setdefault(h['mes_key'], dias_uteis(h['mes_key']))
dias.setdefault(hoje.strftime('%Y-%m'), dias_uteis(hoje.strftime('%Y-%m')))

novo = {
    'generated_at': agora.strftime('%Y-%m-%dT%H:%M'),
    'fonte': {'historico': 'Sistema Pós-Obra Clarus', 'aberto': 'Sistema Pós-Obra Clarus'},
    'categorias_def': categorias,
    'historico': historico,
    'aberto': aberto,
    'dias_trabalhados_por_mes': dict(sorted(dias.items())),
    'obras_ordem_entrega': [o[0] for o in obras],
    'obras_info': [{'obra': n, 'qtd_apartamentos': q, 'data_entrega': de.isoformat() if de else None, 'fim_garantia': fg.isoformat() if fg else None} for n, q, de, fg in obras],
}
dados = json.dumps(novo, ensure_ascii=False).replace('</', '<\\/')
html = html[:m.start(2)] + dados + html[m.end(2):]
open(ARQ, 'w', encoding='utf-8').write(html)
print(f"historico={len(historico)} aberto={len(aberto)} gerado={novo['generated_at']}")
