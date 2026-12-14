#!/usr/bin/env bash
# GridForce: atualizações automáticas sem segredos.
# O GitHub entra no Azure com uma identidade federada (OIDC): não há senha nenhuma a copiar.
# Também desliga o método antigo (webhook com senha) e anula as senhas que ficaram expostas.
set -u
RG="${RG:-gridforce-rg}"
REPO="Enforce-SA/gridforce-plataforma"
NOME="GridForce GitHub publicação"
ok()   { echo -e "\e[32m✔ $*\e[0m"; }
erro() { echo -e "\e[31m✘ $*\e[0m"; }
SUB_ID=$(az account list --all --query "[?name=='${SUBSCRICAO:-AzurePlan}'].id | [0]" -o tsv)
az account set --subscription "$SUB_ID"
TENANT=$(az account show --query tenantId -o tsv)

# 1. Desligar o webhook e anular as senhas de publicação
for APP in gridforce-prd gridforce-qua; do
  BASE="https://management.azure.com/subscriptions/${SUB_ID}/resourceGroups/${RG}/providers/Microsoft.Web/sites/${APP}"
  az webapp deployment container config -g "$RG" -n "$APP" --enable-cd false -o none
  az rest --method post -o none --url "${BASE}/newpassword?api-version=2022-03-01"
  az rest --method put -o none --url "${BASE}/basicPublishingCredentialsPolicies/scm?api-version=2022-03-01" \
    --body '{"properties":{"allow":false}}'
  ok "$APP: método antigo desligado e senhas anuladas"
done

# 2. Identidade para o GitHub
APPID=$(az ad app list --display-name "$NOME" --query "[0].appId" -o tsv)
[ -z "$APPID" ] && APPID=$(az ad app create --display-name "$NOME" --sign-in-audience AzureADMyOrg --query appId -o tsv)
[ -z "$APPID" ] && { erro "Não consegui criar a identidade"; exit 1; }
az ad sp show --id "$APPID" -o none 2>/dev/null || az ad sp create --id "$APPID" -o none
# O GitHub desta organização identifica o repositório pelos números fixos (dono@id/repo@id)
REPO_ID="Enforce-SA@358355591/gridforce-plataforma@1463064616"
for RAMO in main qualidade; do
  for par in "github-$RAMO:${REPO}" "githubid-$RAMO:${REPO_ID}"; do
    CNOME="${par%%:*}"; CREPO="${par#*:}"
    az ad app federated-credential show --id "$APPID" --federated-credential-id "$CNOME" -o none 2>/dev/null || \
    az ad app federated-credential create --id "$APPID" -o none --parameters "{
      \"name\": \"$CNOME\",
      \"issuer\": \"https://token.actions.githubusercontent.com\",
      \"subject\": \"repo:${CREPO}:ref:refs/heads/${RAMO}\",
      \"audiences\": [\"api://AzureADTokenExchange\"]}"
  done
done
ok "Identidade '$NOME' aceita o GitHub (ramos main e qualidade)"

# 3. Só pode reiniciar as apps deste grupo de recursos
SCOPE="/subscriptions/${SUB_ID}/resourceGroups/${RG}"
SP_OBJ=$(az ad sp show --id "$APPID" --query id -o tsv)
for i in 1 2 3 4 5 6; do
  az role assignment create --assignee-object-id "$SP_OBJ" --assignee-principal-type ServicePrincipal \
    --role "Website Contributor" --scope "$SCOPE" -o none 2>/tmp/gf_role.txt && { ok "Permissão: reiniciar as apps do $RG"; break; }
  [ $i = 6 ] && { erro "Permissão falhou:"; tail -c 400 /tmp/gf_role.txt; }
  sleep 10
done

echo
echo "Envie ao Claude estes três códigos (não são secretos):"
echo "  CLIENT_ID=$APPID"
echo "  TENANT_ID=$TENANT"
echo "  SUBSCRIPTION_ID=$SUB_ID"
