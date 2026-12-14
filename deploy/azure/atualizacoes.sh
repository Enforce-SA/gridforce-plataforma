#!/usr/bin/env bash
# GridForce: liga as atualizações automáticas (cada imagem nova no GitHub reinicia a app no Azure).
# Mostra dois endereços secretos para colar no GitHub (Settings > Secrets and variables > Actions).
set -u
RG="${RG:-gridforce-rg}"
SUB_ID=$(az account list --all --query "[?name=='${SUBSCRICAO:-AzurePlan}'].id | [0]" -o tsv)
az account set --subscription "$SUB_ID"
for def in "gridforce-prd:AZURE_WEBHOOK_PRODUCAO" "gridforce-qua:AZURE_WEBHOOK_QUALIDADE"; do
  IFS=: read -r APP NOME <<< "$def"
  # o webhook do Azure usa as credenciais de publicação, que vêm desligadas nas apps novas
  az rest --method put -o none \
    --url "https://management.azure.com/subscriptions/${SUB_ID}/resourceGroups/${RG}/providers/Microsoft.Web/sites/${APP}/basicPublishingCredentialsPolicies/scm?api-version=2022-03-01" \
    --body '{"properties":{"allow":true}}'
  if [ "${RENOVAR:-0}" = 1 ]; then  # gera uma senha de publicação nova (a antiga deixa de funcionar)
    az rest --method post -o none \
      --url "https://management.azure.com/subscriptions/${SUB_ID}/resourceGroups/${RG}/providers/Microsoft.Web/sites/${APP}/newpassword?api-version=2022-03-01" \
      && echo -e "\e[32m✔ $APP: senha antiga anulada\e[0m"
  fi
  URL=$(az webapp deployment container config -g "$RG" -n "$APP" --enable-cd true --query CI_CD_URL -o tsv)
  echo
  echo -e "\e[32m✔ $APP: atualizações automáticas ligadas\e[0m"
  echo "   Nome do segredo:  $NOME"
  echo "   Valor (secreto):  $URL"
done
echo
echo "Cole cada valor no GitHub como indicado pelo Claude. Não envie estes valores ao Claude nem por email."
