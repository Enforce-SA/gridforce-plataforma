#!/usr/bin/env bash
# GridForce: (re)configura o login Microsoft (Easy Auth v2) nas duas apps, como o portal faz.
# Reutiliza os registos de aplicação "GridForce gridforce-prd/-qua" criados pelo configurar.sh.
set -u
RG="${RG:-gridforce-rg}"
SUB_ID=$(az account list --all --query "[?name=='${SUBSCRICAO:-AzurePlan}'].id | [0]" -o tsv)
az account set --subscription "$SUB_ID"
TENANT=$(az account show --query tenantId -o tsv)
ok()   { echo -e "\e[32m✔ $*\e[0m"; }
erro() { echo -e "\e[31m✘ $*\e[0m"; }
FALHAS=0

for APP in gridforce-qua gridforce-prd; do
  echo; echo "== $APP =="
  URL="https://${APP}.azurewebsites.net"
  APPID=$(az ad app list --display-name "GridForce ${APP}" --query "[0].appId" -o tsv)
  if [ -z "$APPID" ]; then erro "Registo de aplicação 'GridForce ${APP}' não encontrado"; FALHAS=1; continue; fi
  OBJID=$(az ad app show --id "$APPID" --query id -o tsv)

  # Endereços de retorno e emissão de id_token
  az ad app update --id "$APPID" --web-redirect-uris "${URL}/.auth/login/aad/callback" \
    --enable-id-token-issuance true -o none && ok "Registo de aplicação atualizado"

  # Segredo novo guardado como definição da app (nunca no ecrã)
  SEGREDO=$(az ad app credential reset --id "$APPID" --display-name "easyauth" --years 2 --append --query password -o tsv 2>/dev/null)
  az webapp config appsettings set -g "$RG" -n "$APP" -o none \
    --settings MICROSOFT_PROVIDER_AUTHENTICATION_SECRET="$SEGREDO" && ok "Segredo do login gravado"
  unset SEGREDO

  # Limpar a configuração antiga (v1): o segredo passa para a definição da app e é apagado da v1
  V1="https://management.azure.com/subscriptions/${SUB_ID}/resourceGroups/${RG}/providers/Microsoft.Web/sites/${APP}/config/authsettings"
  az rest --method put --url "${V1}?api-version=2022-03-01" -o none --body \
    '{"properties":{"enabled":false,"clientSecret":"","clientSecretSettingName":"MICROSOFT_PROVIDER_AUTHENTICATION_SECRET","clientSecretCertificateThumbprint":""}}'
  RESTO=$(az rest --method post --url "${V1}/list?api-version=2022-03-01" --query "length(properties.clientSecret || '')" -o tsv 2>/dev/null)
  if [ "${RESTO:-0}" = "0" ]; then ok "Login antigo removido"; else
    az rest --method put --url "${V1}?api-version=2022-03-01" -o none --body \
      '{"properties":{"enabled":false,"clientSecret":null,"clientSecretSettingName":"MICROSOFT_PROVIDER_AUTHENTICATION_SECRET"}}'
    RESTO=$(az rest --method post --url "${V1}/list?api-version=2022-03-01" --query "length(properties.clientSecret || '')" -o tsv 2>/dev/null)
    [ "${RESTO:-0}" = "0" ] && ok "Login antigo removido" || erro "O segredo antigo continua gravado"
  fi

  # Configuração Easy Auth v2
  cat > /tmp/gf_auth.json <<EOF
{
  "properties": {
    "platform": { "enabled": true, "runtimeVersion": "~1" },
    "globalValidation": {
      "requireAuthentication": true,
      "unauthenticatedClientAction": "RedirectToLoginPage",
      "redirectToProvider": "azureactivedirectory"
    },
    "identityProviders": {
      "azureActiveDirectory": {
        "enabled": true,
        "registration": {
          "openIdIssuer": "https://sts.windows.net/${TENANT}/v2.0",
          "clientId": "${APPID}",
          "clientSecretSettingName": "MICROSOFT_PROVIDER_AUTHENTICATION_SECRET"
        },
        "login": { "disableWWWAuthenticate": false },
        "validation": {
          "allowedAudiences": [ "api://${APPID}", "${APPID}" ],
          "defaultAuthorizationPolicy": { "allowedApplications": [] }
        }
      }
    },
    "login": { "tokenStore": { "enabled": true } },
    "httpSettings": { "requireHttps": true, "forwardProxy": { "convention": "NoProxy" } }
  }
}
EOF
  if az rest --method put \
      --url "https://management.azure.com/subscriptions/${SUB_ID}/resourceGroups/${RG}/providers/Microsoft.Web/sites/${APP}/config/authsettingsV2?api-version=2022-03-01" \
      --body @/tmp/gf_auth.json -o none; then
    ok "Login Microsoft configurado (v2)"
  else
    erro "Falhou a configuração do login"; FALHAS=1
  fi
  rm -f /tmp/gf_auth.json
  az webapp restart -g "$RG" -n "$APP" -o none && ok "App reiniciada"
  sleep 20
  curl -s -o /dev/null -m 60 -H "Accept: text/html" -w "Teste: HTTP %{http_code} -> %{redirect_url}\n" "${URL}/"
done
echo
if [ "$FALHAS" = 0 ]; then
  ok "Feito. Abra os endereços no browser (de preferência numa janela anónima)."
else
  erro "Houve erros. Envie este texto ao Claude."
fi
