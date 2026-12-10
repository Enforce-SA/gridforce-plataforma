#!/usr/bin/env bash
# GridForce: puxa a imagem mais recente para uma app (por omissão Qualidade) e ativa a cache persistente.
#   APP=gridforce-prd bash <(...)   para a Produção
set -u
RG="${RG:-gridforce-rg}"; APP="${APP:-gridforce-qua}"
SUB_ID=$(az account list --all --query "[?name=='${SUBSCRICAO:-AzurePlan}'].id | [0]" -o tsv)
az account set --subscription "$SUB_ID"
az webapp config appsettings set -g "$RG" -n "$APP" -o none --settings \
  WEBSITES_ENABLE_APP_SERVICE_STORAGE=true GRIDFORCE_CACHE=/home/gridforce-cache \
  && echo -e "\e[32m✔ Cache persistente ativa em $APP\e[0m"
az webapp restart -g "$RG" -n "$APP" -o none && echo -e "\e[32m✔ $APP reiniciada com a imagem mais recente\e[0m"
echo "Aguarde 1 a 2 minutos e recarregue a página. A versão aparece no fundo da página."
