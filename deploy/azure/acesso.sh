#!/usr/bin/env bash
# GridForce: limita quem pode entrar em cada app (Produção e Qualidade).
# Só entram as pessoas atribuídas; quem corre o comando fica sempre atribuído às duas.
#   PRD="ana@enforce.pt rui@enforce.pt" QUA="ana@enforce.pt" bash <(curl -sL .../acesso.sh)
# Pode voltar a correr para acrescentar pessoas. Para retirar alguém: REMOVER="email" bash <(...)
set -u
ok()   { echo -e "\e[32m✔ $*\e[0m"; }
erro() { echo -e "\e[31m✘ $*\e[0m"; }
G="https://graph.microsoft.com/v1.0"
EU=$(az ad signed-in-user show --query id -o tsv)

user_id() {  # aceita contas da Enforce e convidados externos (pelo email)
  local e="$1" id
  id=$(az ad user show --id "$e" --query id -o tsv 2>/dev/null)
  [ -z "$id" ] && id=$(az ad user list --filter "mail eq '$e' or otherMails/any(m:m eq '$e')" --query "[0].id" -o tsv 2>/dev/null)
  echo "$id"
}

for def in "gridforce-prd:${PRD:-}" "gridforce-qua:${QUA:-}"; do
  APP="${def%%:*}"; LISTA="${def#*:}"
  echo; echo "== $APP =="
  APPID=$(az ad app list --display-name "GridForce ${APP}" --query "[0].appId" -o tsv)
  SP=$(az ad sp show --id "$APPID" --query id -o tsv)
  [ -z "$SP" ] && { erro "Aplicação empresarial não encontrada"; continue; }
  JA=$(az rest --method get --url "$G/servicePrincipals/$SP/appRoleAssignedTo" --query "value[].principalId" -o tsv)
  for e in "__eu__" $LISTA; do
    if [ "$e" = "__eu__" ]; then U="$EU"; NOMEU="você"; else U=$(user_id "$e"); NOMEU="$e"; fi
    if [ -z "$U" ]; then erro "$e não existe no Entra ID da Enforce (externos têm de ser convidados primeiro)"; continue; fi
    if echo "$JA" | grep -qx "$U"; then ok "$NOMEU já tinha acesso"; continue; fi
    az rest --method post -o none --url "$G/servicePrincipals/$SP/appRoleAssignedTo" \
      --body "{\"principalId\":\"$U\",\"resourceId\":\"$SP\",\"appRoleId\":\"00000000-0000-0000-0000-000000000000\"}" \
      && ok "$NOMEU com acesso" || erro "Falhou atribuir $NOMEU"
  done
  for e in ${REMOVER:-}; do
    U=$(user_id "$e"); [ -z "$U" ] && continue
    AID=$(az rest --method get --url "$G/servicePrincipals/$SP/appRoleAssignedTo" --query "value[?principalId=='$U'].id | [0]" -o tsv)
    [ -n "$AID" ] && az rest --method delete --url "$G/servicePrincipals/$SP/appRoleAssignedTo/$AID" -o none && ok "$e sem acesso"
  done
  # Só depois de garantir o seu acesso é que se fecha a porta aos restantes
  az ad sp update --id "$SP" --set appRoleAssignmentRequired=true -o none && ok "Acesso restrito às pessoas atribuídas"
  echo "Com acesso:"
  az rest --method get --url "$G/servicePrincipals/$SP/appRoleAssignedTo" --query "value[].principalDisplayName" -o tsv | sed 's/^/   - /'
done
echo
echo "Pode enviar esta captura ao Claude (não tem segredos)."
