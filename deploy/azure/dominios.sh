#!/usr/bin/env bash
# GridForce: liga os domínios próprios às apps, com certificado gerido (grátis) e login.
# Correr só depois de os registos DNS (CNAME + TXT asuid) estarem criados.
set -u
RG="${RG:-gridforce-rg}"
SUB_ID=$(az account list --all --query "[?name=='${SUBSCRICAO:-AzurePlan}'].id | [0]" -o tsv)
az account set --subscription "$SUB_ID"
ok()   { echo -e "\e[32m✔ $*\e[0m"; }
erro() { echo -e "\e[31m✘ $*\e[0m"; }
FALHAS=0
for def in "gridforce-prd:gridforce.enforce.pt" "gridforce-qua:qualidade.gridforce.enforce.pt"; do
  IFS=: read -r APP DOM <<< "$def"
  echo; echo "== $APP -> $DOM =="
  if az webapp config hostname list -g "$RG" --webapp-name "$APP" --query "[].name" -o tsv | grep -qx "$DOM"; then
    :
  elif ! az webapp config hostname add -g "$RG" --webapp-name "$APP" --hostname "$DOM" -o none; then
    erro "O Azure ainda não vê os registos DNS de $DOM (pode demorar até 1 hora)."; FALHAS=1; continue
  fi
  ok "Domínio ligado"
  THUMB=$(az webapp config ssl list -g "$RG" --query "[?subjectName=='${DOM}'].thumbprint | [0]" -o tsv 2>/dev/null)
  if [ -z "$THUMB" ]; then
    THUMB=$(az webapp config ssl create -g "$RG" -n "$APP" --hostname "$DOM" --query thumbprint -o tsv 2>/tmp/gf_ssl.txt)
    [ -z "$THUMB" ] && { echo "Mensagem do Azure:"; tail -c 600 /tmp/gf_ssl.txt; echo; }
    [ -z "$THUMB" ] && THUMB=$(az webapp config ssl list -g "$RG" --query "[?subjectName=='${DOM}'].thumbprint | [0]" -o tsv 2>/dev/null)
  fi
  if [ -n "$THUMB" ] && az rest --method put -o none \
      --url "https://management.azure.com/subscriptions/${SUB_ID}/resourceGroups/${RG}/providers/Microsoft.Web/sites/${APP}/hostNameBindings/${DOM}?api-version=2022-03-01" \
      --body "{\"properties\":{\"siteName\":\"${APP}\",\"sslState\":\"SniEnabled\",\"thumbprint\":\"${THUMB}\"}}"; then
    ok "Certificado https ativo"
  else
    erro "Certificado ainda não emitido (pode voltar a correr daqui a uns minutos)"; FALHAS=1
  fi
  APPID=$(az ad app list --display-name "GridForce ${APP}" --query "[0].appId" -o tsv)
  az ad app update --id "$APPID" --web-redirect-uris \
    "https://${APP}.azurewebsites.net/.auth/login/aad/callback" "https://${DOM}/.auth/login/aad/callback" -o none \
    && ok "Login aceita o novo endereço"
done
echo
[ "$FALHAS" = 0 ] && ok "Feito. Abra https://gridforce.enforce.pt e https://qualidade.gridforce.enforce.pt" || erro "Houve erros. Envie este texto ao Claude."
