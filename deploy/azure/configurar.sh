#!/usr/bin/env bash
# GridForce: configuração inicial no Azure (correr no Azure Cloud Shell, modo Bash).
#
#   bash <(curl -sL https://raw.githubusercontent.com/enforce-sa/gridforce-plataforma/claude/project-thread-0hc4dy/deploy/azure/configurar.sh)
#
# Cria (ou atualiza, se já existirem):
#   grupo de recursos gridforce-rg em Spain Central (o fornecedor pediu para evitar West Europe);
#   sem capacidade, tenta outro grupo em Spain Central, depois France Central e North Europe
#   plano App Service Linux B2 gridforce-plan
#   Web Apps gridforce-prd (imagem :producao) e gridforce-qua (imagem :qualidade)
#   login obrigatório com contas Microsoft da Enforce (Easy Auth, Entra ID)
# Pede as duas chaves (ENTSOE_TOKEN e GRIDFORCE_LIB_TOKEN) sem as mostrar no ecrã.
# Pode correr-se mais de uma vez sem estragar nada.

set -u
SUBSCRICAO="${SUBSCRICAO:-AzurePlan}"
PLANO="gridforce-plan"
SKU="${SKU:-B2}"
IMAGEM="ghcr.io/enforce-sa/gridforce"
APPS=("gridforce-prd:producao:projetos" "gridforce-qua:qualidade:projetos_qualidade")

ok()   { echo -e "\e[32m✔ $*\e[0m"; }
info() { echo -e "\e[36m• $*\e[0m"; }
erro() { echo -e "\e[31m✘ $*\e[0m"; }
FALHAS=0

echo
echo "=== GridForce: configuração no Azure ==="
echo

# 1. Subscrição
SUB_ID=$(az account list --all --query "[?name=='${SUBSCRICAO}'].id | [0]" -o tsv 2>/dev/null)
if [ -z "$SUB_ID" ]; then
  erro "Não encontrei a subscrição '${SUBSCRICAO}'. Subscrições visíveis:"
  az account list --all --query "[].{nome:name, estado:state}" -o table
  echo "Envie esta lista ao Claude."
  exit 1
fi
az account set --subscription "$SUB_ID"
TENANT=$(az account show --query tenantId -o tsv)
ok "Subscrição ${SUBSCRICAO}"

# 2. Chaves (não ficam no ecrã nem no histórico)
echo
read -r -s -p "Cole a chave ENTSOE_TOKEN e carregue Enter: " ENTSOE_TOKEN; echo
read -r -s -p "Cole a chave GRIDFORCE_LIB_TOKEN e carregue Enter: " LIB_TOKEN; echo
if [ -z "$ENTSOE_TOKEN" ] || [ -z "$LIB_TOKEN" ]; then
  erro "Faltou uma das chaves. Volte a correr o comando."
  exit 1
fi
echo

# 3. Fornecedores de recursos necessários (numa subscrição nova podem estar desligados)
az provider register --namespace Microsoft.Web --wait >/dev/null 2>&1
ok "Serviço App Service ativo na subscrição"

# 4. Grupo de recursos e plano
# Se Spain Central não tiver capacidade B2, tenta outro grupo na mesma região
# (o Azure pode colocá-lo noutro centro) e depois France Central e North Europe.
RG=""; LOC=""
existe_plano() { az appservice plan show -g "$1" -n "$PLANO" -o none 2>/dev/null; }
CANDS="gridforce-rg:spaincentral gridforce-es-rg:spaincentral gridforce-fr-rg:francecentral gridforce-ne-rg:northeurope"
[ -n "${REGIAO:-}" ] && CANDS="gridforce-rg:${REGIAO}"
for cand in $CANDS; do
  IFS=: read -r CRG CLOC <<< "$cand"
  if az group show -n "$CRG" -o none 2>/dev/null && existe_plano "$CRG"; then
    RG="$CRG"; LOC="$CLOC"; az appservice plan update -g "$RG" -n "$PLANO" --sku "$SKU" -o none; break
  fi
  info "A tentar $CLOC (grupo $CRG)..."
  az group create -n "$CRG" -l "$CLOC" -o none || continue
  if az appservice plan create -g "$CRG" -n "$PLANO" -l "$CLOC" --is-linux --sku "$SKU" -o none 2>/tmp/gf_erro.txt; then
    RG="$CRG"; LOC="$CLOC"; break
  fi
  info "Sem capacidade em $CLOC neste momento: $(head -c 120 /tmp/gf_erro.txt)"
  if [ "$(az resource list -g "$CRG" --query 'length(@)' -o tsv)" = "0" ]; then
    az group delete -n "$CRG" -y --no-wait -o none
  fi
done
if [ -z "$RG" ]; then
  erro "Nenhuma região tinha capacidade B2. Envie este ecrã ao Claude."
  exit 1
fi
ok "Grupo de recursos $RG, plano $PLANO ($SKU Linux) em $LOC"

# 5. As duas aplicações
for def in "${APPS[@]}"; do
  IFS=: read -r APP TAG PASTA <<< "$def"
  echo
  info "Aplicação $APP (imagem :$TAG)"
  if ! az webapp show -g "$RG" -n "$APP" -o none 2>/dev/null; then
    if ! az webapp create -g "$RG" -p "$PLANO" -n "$APP" \
         --container-image-name "${IMAGEM}:${TAG}" -o none; then
      erro "Não consegui criar $APP (o nome pode já estar ocupado no Azure). Envie esta mensagem ao Claude."
      FALHAS=1; continue
    fi
  else
    az webapp config container set -g "$RG" -n "$APP" \
      --container-image-name "${IMAGEM}:${TAG}" -o none
  fi
  # Fica parada até o login Microsoft estar ativo
  az webapp stop -g "$RG" -n "$APP" -o none
  ok "Criada (parada até o login estar ativo)"

  az webapp config set -g "$RG" -n "$APP" --always-on true --web-sockets-enabled true \
    --min-tls-version 1.2 --ftps-state Disabled --http20-enabled true -o none
  az webapp update -g "$RG" -n "$APP" --https-only true -o none
  ok "Always On, WebSockets, só HTTPS, TLS 1.2"

  az webapp config appsettings set -g "$RG" -n "$APP" -o none --settings \
    WEBSITES_PORT=8000 PORT=8000 \
    GRIDFORCE_ENV="$TAG" GRIDFORCE_LIB_FOLDER="$PASTA" \
    ENTSOE_TOKEN="$ENTSOE_TOKEN" GRIDFORCE_LIB_TOKEN="$LIB_TOKEN"
  az webapp config appsettings delete -g "$RG" -n "$APP" --setting-names APP_PASSWORD -o none 2>/dev/null
  ok "Chaves e definições gravadas"

  # Login Microsoft (Entra ID, só contas da Enforce)
  URL="https://${APP}.azurewebsites.net"
  APPID=$(az ad app list --display-name "GridForce ${APP}" --query "[0].appId" -o tsv 2>/dev/null)
  if [ -z "$APPID" ]; then
    APPID=$(az ad app create --display-name "GridForce ${APP}" --sign-in-audience AzureADMyOrg \
      --web-redirect-uris "${URL}/.auth/login/aad/callback" \
      --enable-id-token-issuance true --query appId -o tsv)
  fi
  AUTH_OK=0
  if [ -n "$APPID" ]; then
    az ad sp show --id "$APPID" -o none 2>/dev/null || az ad sp create --id "$APPID" -o none
    SEGREDO=$(az ad app credential reset --id "$APPID" --display-name "easyauth" --years 2 --append --query password -o tsv)
    if [ -n "$SEGREDO" ]; then
      az webapp config appsettings set -g "$RG" -n "$APP" -o none \
        --settings MICROSOFT_PROVIDER_AUTHENTICATION_SECRET="$SEGREDO"
      cat > /tmp/gf_auth.json <<EOF2
{"properties":{
  "platform":{"enabled":true,"runtimeVersion":"~1"},
  "globalValidation":{"requireAuthentication":true,"unauthenticatedClientAction":"RedirectToLoginPage","redirectToProvider":"azureactivedirectory"},
  "identityProviders":{"azureActiveDirectory":{"enabled":true,
    "registration":{"openIdIssuer":"https://sts.windows.net/${TENANT}/v2.0","clientId":"${APPID}","clientSecretSettingName":"MICROSOFT_PROVIDER_AUTHENTICATION_SECRET"},
    "validation":{"allowedAudiences":["api://${APPID}","${APPID}"]}}},
  "login":{"tokenStore":{"enabled":true}},
  "httpSettings":{"requireHttps":true}}}
EOF2
      az rest --method put -o none --body @/tmp/gf_auth.json \
        --url "https://management.azure.com/subscriptions/${SUB_ID}/resourceGroups/${RG}/providers/Microsoft.Web/sites/${APP}/config/authsettingsV2?api-version=2022-03-01" \
        && AUTH_OK=1
      rm -f /tmp/gf_auth.json
    fi
  fi
  if [ "$AUTH_OK" = 1 ]; then
    ok "Login Microsoft ativo (registo de aplicação 'GridForce ${APP}')"
    az webapp start -g "$RG" -n "$APP" -o none && ok "Aplicação ligada: $URL"
  else
    erro "Não consegui ativar o login Microsoft em $APP. A aplicação fica parada por segurança."
    FALHAS=1
  fi
done

echo
echo "=== Resumo ==="
az webapp list -g "$RG" --query "[].{app:name, estado:state, endereco:defaultHostName}" -o table
echo
if [ "$FALHAS" = 0 ]; then
  ok "Tudo pronto. A primeira abertura pode demorar 2 a 3 minutos (o Azure descarrega a imagem)."
else
  erro "Houve erros (a vermelho acima). Copie todo o texto deste ecrã e envie ao Claude."
fi
