#!/usr/bin/env bash
# GridForce: mostra o estado e os registos das apps no Azure (não mostra chaves).
set -u
RG="${RG:-gridforce-rg}"
SUB_ID=$(az account list --all --query "[?name=='${SUBSCRICAO:-AzurePlan}'].id | [0]" -o tsv)
az account set --subscription "$SUB_ID"
for APP in gridforce-qua gridforce-prd; do
  echo; echo "================ $APP ================"
  az webapp log config -g "$RG" -n "$APP" --docker-container-logging filesystem -o none 2>/dev/null
  echo "-- Configuração"
  az webapp show -g "$RG" -n "$APP" --query "{estado:state, imagem:siteConfig.linuxFxVersion, httpsOnly:httpsOnly}" -o yaml
  az webapp config show -g "$RG" -n "$APP" --query "{linux:linuxFxVersion, websockets:webSocketsEnabled, alwaysOn:alwaysOn}" -o yaml
  echo "-- Definições (só nomes)"
  az webapp config appsettings list -g "$RG" -n "$APP" --query "[].name" -o tsv | tr '\n' ' '; echo
  echo "-- Login"
  az webapp auth show -g "$RG" -n "$APP" --query "{ativo:enabled, acao:unauthenticatedClientAction, emissor:issuer}" -o yaml 2>/dev/null
  echo "-- Resposta do endereço (sem login)"
  curl -s -o /dev/null -m 60 -w "HTTP %{http_code} -> %{redirect_url}\n" "https://${APP}.azurewebsites.net/"
  echo "-- Últimas linhas dos registos do contentor"
  rm -rf /tmp/gf_logs && mkdir -p /tmp/gf_logs
  az webapp log download -g "$RG" -n "$APP" --log-file /tmp/gf_logs/l.zip -o none 2>/dev/null
  if [ -s /tmp/gf_logs/l.zip ]; then
    (cd /tmp/gf_logs && unzip -oq l.zip)
    for f in $(ls -t $(find /tmp/gf_logs -name "*docker*.log") 2>/dev/null | head -2); do
      echo "[$(basename "$f")]"; tail -n 25 "$f" | grep -v -i -E "token|secret|password" ; done
  else
    echo "(sem registos ainda)"
  fi
done
echo
echo "Fim. Envie uma captura (ou várias) de todo este texto ao Claude."
