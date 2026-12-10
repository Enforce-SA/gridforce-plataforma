#!/usr/bin/env bash
# GridForce: testa, a partir do próprio servidor da app no Azure, se as fontes de dados respondem.
set -u
RG="${RG:-gridforce-rg}"; APP="${APP:-gridforce-qua}"
SUB_ID=$(az account list --all --query "[?name=='${SUBSCRICAO:-AzurePlan}'].id | [0]" -o tsv)
az account set --subscription "$SUB_ID"
TOKEN=$(az account get-access-token --query accessToken -o tsv)
D=$(date -d "-3 days" +%Y%m%d); Y=$(date -d "-1 year" +%Y)
declare -A URLS=(
  ["OMIE dia"]="https://www.omie.es/es/file-download?parents=marginalpdbcpt&filename=marginalpdbcpt_${D}.1"
  ["OMIE ano"]="https://www.omie.es/es/file-download?parents=marginalpdbcpt&filename=marginalpdbcpt_${Y}.zip"
  ["ENTSO-E"]="https://web-api.tp.entsoe.eu/api"
  ["PVGIS"]="https://re.jrc.ec.europa.eu/api/v5_3/seriescalc?lat=38.7&lon=-9.1&startyear=2020&endyear=2020&pvcalculation=1&peakpower=1&loss=14&outputformat=json"
  ["GitHub"]="https://api.github.com"
)
echo "Teste a partir de $APP (pode demorar 1 a 2 minutos):"
for k in "OMIE dia" "OMIE ano" "ENTSO-E" "PVGIS" "GitHub"; do
  CMD="curl -s -o /dev/null -m 60 -A Mozilla/5.0 -w HTTP_%{http_code}_em_%{time_total}s ${URLS[$k]}"
  R=$(curl -s -m 90 -X POST "https://${APP}.scm.azurewebsites.net/api/command" \
       -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
       -d "$(printf '{"command":"%s","dir":"/home"}' "${CMD//\"/\\\"}")")
  OUT=$(echo "$R" | python3 -c "import sys,json
try:
  d=json.load(sys.stdin); print((d.get('Output') or d.get('Error') or '').strip() or '?')
except Exception: print('sem resposta')")
  printf "%-10s %s\n" "$k" "$OUT"
done
echo
echo "Copie este quadro e envie ao Claude. (000 = não respondeu)"
