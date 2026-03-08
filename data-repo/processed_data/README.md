# `processed_data` — tabelas unificadas a partir de `raw_data`

Este diretório agora concentra os dados **associados e unidos** entre CSV e JSON sempre que foi possível fazer correspondência confiável por partida.

## O que mudou

- As tabelas separadas por origem (`*_csv_clean.csv` e `json_*_clean.csv`) foram removidas.
- Foi criada uma estrutura única por domínio de dado: partidas, estatísticas, gols e cartões.
- Onde havia chave de associação, os dados de CSV e JSON foram unidos na mesma linha (`source_presence = csv+json`).
- Onde não houve associação possível, o registro foi mantido como `csv` ou `json`, sem descarte de informação.

## Tabelas geradas

- `matches_unified.csv`
  - **Grão**: 1 linha por partida unificada.
  - **Chave principal**: `unified_match_id`.
  - **Conteúdo**: contexto completo da partida (data, hora, times, placar, estádio, técnico, formação), com colunas vindas de CSV/JSON e colunas consolidadas finais (ex.: `home_team`, `home_score`, `match_date_iso`).
  - **Sinal de origem**: `source_presence` (`csv+json`, `csv` ou `json`).

- `match_associations.csv`
  - **Grão**: 1 linha por partida do CSV.
  - **Chave**: `csv_match_id`.
  - **Conteúdo**: par com `json_match_id` quando encontrado, método de associação (`association_method`) e flag `associated`.
  - **Uso**: auditoria/validação da qualidade de match CSV↔JSON.

- `match_team_stats_unified.csv`
  - **Grão**: 1 linha por time em uma partida.
  - **Chave de relacionamento**: `unified_match_id` + `team`.
  - **Conteúdo**: estatísticas por time (`shots`, `passes`, `possession_pct`, `fouls`, cartões, etc.) com campos de origem (`*_csv`, `*_json`) e campo consolidado.
  - **Observação**: para uma partida típica há 2 linhas (mandante e visitante).

- `goal_events_unified.csv`
  - **Grão**: 1 linha por evento de gol.
  - **Chave de relacionamento**: `unified_match_id`.
  - **Conteúdo**: time, jogador, minuto (raw/base/acréscimo/total), tipo de gol do CSV (`goal_type_csv`) e flags do JSON (`is_penalty_json`, `is_own_goal_json`).
  - **Uso**: análise temporal de gols por jogo/time/jogador.

- `card_events_unified.csv`
  - **Grão**: 1 linha por evento de cartão.
  - **Chave de relacionamento**: `unified_match_id`.
  - **Conteúdo**: time, jogador, cor do cartão, camisa/posição e minuto (raw/base/acréscimo/total), com união CSV+JSON quando associável.
  - **Uso**: disciplina por partida/time/jogador e análise por minuto.

## Como os arquivos se conversam

- Tabela central: `matches_unified.csv` (tudo se conecta por `unified_match_id`).
- Para enriquecer partida com estatísticas de time:
  - `matches_unified.unified_match_id = match_team_stats_unified.unified_match_id`
- Para enriquecer partida com eventos:
  - `matches_unified.unified_match_id = goal_events_unified.unified_match_id`
  - `matches_unified.unified_match_id = card_events_unified.unified_match_id`
- Para rastrear o vínculo original CSV↔JSON:
  - `matches_unified.csv_match_id = match_associations.csv_match_id`
  - `matches_unified.json_match_id = match_associations.json_match_id`

## Leitura recomendada (fluxo)

1. Comece por `matches_unified.csv` para selecionar temporada/rodada/time.
2. Junte `match_team_stats_unified.csv` para métricas coletivas por time.
3. Junte `goal_events_unified.csv` e `card_events_unified.csv` para granularidade de eventos.
4. Use `match_associations.csv` quando precisar auditar casos não associados.

## Cobertura da associação de partidas

Resumo atual:

- Partidas CSV: `8785`
- Partidas JSON: `9165`
- Partidas CSV associadas ao JSON: `8784`
- Partidas CSV sem par JSON: `1`
- Partidas somente JSON: `381` (inclui a temporada extra que não existe no CSV)

## Script usado para extração/unificação

- Arquivo: `processed_data/extract_raw_data.py`
- Execução (na raiz `data-repo`):

```bash
python3 processed_data/extract_raw_data.py
```

O script reprocessa tudo a partir de `raw_data`, remove os arquivos legados separados e sobrescreve os arquivos unificados deste diretório.
