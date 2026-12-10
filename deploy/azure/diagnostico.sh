#!/usr/bin/env bash
# GridForce: teste de quota/capacidade App Service Linux na subscrição AzurePlan.
# Cria e apaga logo a seguir um plano de teste por combinação (custo de cêntimos, no máximo).
# Não pede chaves e não toca em nada da GridForce.
set -u
SUBSCRICAO="${SUBSCRICAO:-AzurePlan}"
SUB_ID=$(az account list --all --query "[?name=='${SUBSCRICAO}'].id | [0]" -o tsv)
[ -z "$SUB_ID" ] && { echo "Subscrição ${SUBSCRICAO} não encontrada"; exit 1; }
az account set --subscription "$SUB_ID"
echo "Subscrição: ${SUBSCRICAO} ($(az account show --query tenantId -o tsv | cut -c1-8)...)"
echo

# Planos que já existam (de testes anteriores ou criados pelo fornecedor)
echo "Planos App Service existentes:"
az appservice plan list --query "[].{plano:name, grupo:resourceGroup, regiao:location, sku:sku.name}" -o table
echo

REGIOES="spaincentral francecentral northeurope germanywestcentral swedencentral italynorth westeurope"
SKUS="B1 B2 B3 P0v3"
RG="gridforce-teste-rg"
printf "%-20s" "região"; for s in $SKUS; do printf "%-8s" "$s"; done; echo
for r in $REGIOES; do
  az group create -n "$RG-$r" -l "$r" -o none 2>/dev/null || { printf "%-20s%s\n" "$r" "(grupo falhou)"; continue; }
  printf "%-20s" "$r"
  for s in $SKUS; do
    if az appservice plan create -g "$RG-$r" -n "teste-$s" -l "$r" --is-linux --sku "$s" -o none 2>/tmp/gf_e.txt; then
      printf "%-8s" "OK"
      az appservice plan delete -g "$RG-$r" -n "teste-$s" -y -o none
    elif grep -qi quota /tmp/gf_e.txt; then printf "%-8s" "quota"
    elif grep -qi "available instances" /tmp/gf_e.txt; then printf "%-8s" "cheio"
    else printf "%-8s" "erro"; tail -c 200 /tmp/gf_e.txt >> /tmp/gf_outros.txt; fi
  done
  echo
  az group delete -n "$RG-$r" -y --no-wait -o none
done
echo
echo "OK = aceita   quota = falta quota na subscrição   cheio = região sem servidores livres"
[ -s /tmp/gf_outros.txt ] && { echo; echo "Outros erros:"; cat /tmp/gf_outros.txt; }
echo
echo "Quotas App Service visíveis (se a extensão quota estiver disponível):"
az extension add --name quota -y --only-show-errors >/dev/null 2>&1 && for r in spaincentral francecentral; do
  az quota list --scope "/subscriptions/$SUB_ID/providers/Microsoft.Web/locations/$r" \
    --query "[?contains(name,'Basic') || contains(name,'B2') || contains(name,'Linux')].{regiao:'$r', nome:name, limite:properties.limit.value}" -o table 2>/dev/null
done
