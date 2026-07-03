# Analista CSAT

Aplicativo Streamlit independente para analisar planilhas XLSX de CSAT, comparar periodos e gerar relatorios em PDF e Excel.

## Como rodar

```bash
cd C:\Users\walace.gorino\Documents\sie\analista_csat
streamlit run app.py
```

## Deploy no Streamlit Community Cloud

1. Suba este projeto para um repositorio GitHub.
2. Acesse `https://share.streamlit.io/` e clique em `Create app`.
3. Escolha o repositorio, branch e use `analista_csat/app.py` como arquivo principal.
4. O `requirements.txt` fica nesta mesma pasta e sera usado automaticamente no deploy.
5. Sugestao de URL: `analista-csat`.

## O que o app faz

- Le abas de periodo em planilhas XLSX.
- Identifica automaticamente os blocos de perguntas e quantitativos.
- Normaliza respostas com espacos extras e variacoes como `Critica`/`Critica`.
- Calcula CSAT positivo, negativo, nota media, resolucao, comentarios e pedido de contato especializado.
- Compara o periodo mais recente contra o anterior.
- Gera graficos, Excel da analise e relatorio PDF.
