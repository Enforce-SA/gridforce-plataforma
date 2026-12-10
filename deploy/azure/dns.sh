#!/usr/bin/env bash
# GridForce: mostra os registos DNS a criar em enforce.pt para os domínios próprios.
set -u
RG="${RG:-gridforce-rg}"
SUB_ID=$(az account list --all --query "[?name=='${SUBSCRICAO:-AzurePlan}'].id | [0]" -o tsv)
az account set --subscription "$SUB_ID"
ID=$(az webapp show -g "$RG" -n gridforce-prd --query customDomainVerificationId -o tsv)
echo
echo "Registos DNS a criar na zona enforce.pt:"
echo
printf "%-8s %-34s %s\n" "Tipo" "Nome" "Valor"
printf "%-8s %-34s %s\n" "CNAME" "gridforce" "gridforce-prd.azurewebsites.net"
printf "%-8s %-34s %s\n" "TXT"   "asuid.gridforce" "$ID"
printf "%-8s %-34s %s\n" "CNAME" "qualidade.gridforce" "gridforce-qua.azurewebsites.net"
printf "%-8s %-34s %s\n" "TXT"   "asuid.qualidade.gridforce" "$ID"
echo
echo "Copie este quadro e envie-o ao Claude."
