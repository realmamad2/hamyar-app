#!/usr/bin/env bash
# Hamyar FastAPI smoke test — exercises the full REST contract against a live server.
set -u
BASE="${BASE:-http://127.0.0.1:8000}"
ADMIN_TOKEN="${ADMIN_TOKEN:-hamyar-admin-secret}"
J=$(mktemp -d)/cj
pass=0; fail=0
chk() { # name expected_http actual_http
  if [ "$2" = "$3" ]; then echo "  ✓ $1 (HTTP $3)"; pass=$((pass+1));
  else echo "  ✗ $1 (expected $2, got $3)"; fail=$((fail+1)); fi
}
jget() { /home/z/.venv/bin/python3 -c "import sys,json; d=json.load(sys.stdin); print($1)"; }

echo "== 1) health =="
code=$(curl -s -o /dev/null -w "%{http_code}" "$BASE/api"); chk "GET /api" 200 "$code"

echo "== 2) login negar + /me =="
curl -s -c "$J" -X POST "$BASE/api/v1/auth/login" -H 'Content-Type: application/json' \
  -d '{"email":"negar@hamyar.app","password":"123456"}' -o /tmp/r_login -w "%{http_code}" > /tmp/c_login
chk "POST /auth/login negar" 200 "$(cat /tmp/c_login)"
code=$(curl -s -b "$J" -o /tmp/r_me -w "%{http_code}" "$BASE/api/v1/me"); chk "GET /me" 200 "$code"
plans=$(cat /tmp/r_me | jget "d['user']['plans']"); echo "     negar plans: $plans"
lvl=$(cat /tmp/r_me | jget "d['user']['level']"); echo "     negar level: $lvl"

echo "== 3) requests list (featured first) =="
code=$(curl -s -b "$J" -o /tmp/r_req -w "%{http_code}" "$BASE/api/v1/requests?page=1"); chk "GET /requests" 200 "$code"
total=$(cat /tmp/r_req | jget "d['total']"); echo "     total: $total"
feat=$(cat /tmp/r_req | jget "d['data'][0]['featured']"); echo "     first featured: $feat"

echo "== 4) login sara (mentor) =="
curl -s -c "$J.sara" -X POST "$BASE/api/v1/auth/login" -H 'Content-Type: application/json' \
  -d '{"email":"sara@hamyar.app","password":"123456"}' -o /tmp/r_sara -w "%{http_code}" > /tmp/c_sara
chk "POST /auth/login sara" 200 "$(cat /tmp/c_sara)"
plans=$(cat /tmp/r_sara | jget "d['user']['plans']"); echo "     sara plans: $plans"
lvl=$(cat /tmp/r_sara | jget "d['user']['level']"); echo "     sara level: $lvl"
ver=$(cat /tmp/r_sara | jget "d['user']['verified']"); echo "     sara verified: $ver"

echo "== 5) helpers list (ranked) =="
code=$(curl -s -b "$J" -o /tmp/r_h -w "%{http_code}" "$BASE/api/v1/helpers"); chk "GET /helpers" 200 "$code"
hcount=$(cat /tmp/r_h | jget "len(d['data'])"); echo "     helpers count: $hcount"
h0=$(cat /tmp/r_h | jget "d['data'][0]['name']"); echo "     top helper: $h0"

echo "== 6) create request (negar has plan1) =="
code=$(curl -s -b "$J" -X POST "$BASE/api/v1/requests" -H 'Content-Type: application/json' \
  -d '{"title":"تست مشتق نمونه","description":"یک درخواست آزمایشی برای تست سرور","category":"ریاضی","cost_type":"free"}' \
  -o /tmp/r_cre -w "%{http_code}"); chk "POST /requests create" 201 "$code"
newid=$(cat /tmp/r_cre | jget "d['id']"); echo "     new request id: $newid"

echo "== 7) request detail =="
code=$(curl -s -b "$J" -o /dev/null -w "%{http_code}" "$BASE/api/v1/requests/$newid"); chk "GET /requests/{id}" 200 "$code"

echo "== 8) messages on r3 (negar owner) =="
# fetch negar's own in_progress request reliably (mine=1 + status filter)
curl -s -b "$J" "$BASE/api/v1/requests?mine=1&status=in_progress" -o /tmp/r_mine -w "%{http_code}" > /tmp/c_mine
r3=$(cat /tmp/r_mine | /home/z/.venv/bin/python3 -c "import sys,json; d=json.load(sys.stdin); print(d['data'][0]['id'] if d['data'] else '')")
echo "     r3 id: $r3"
if [ -n "$r3" ]; then
  code=$(curl -s -b "$J" -o /tmp/r_msg -w "%{http_code}" "$BASE/api/v1/requests/$r3/messages"); chk "GET messages" 200 "$code"
  mcount=$(cat /tmp/r_msg | jget "len(d['data'])"); echo "     messages: $mcount"
  code=$(curl -s -b "$J" -X POST "$BASE/api/v1/requests/$r3/messages" -H 'Content-Type: application/json' \
    -d '{"body":"پیام تست از سرور FastAPI"}' -o /tmp/r_newmsg -w "%{http_code}"); chk "POST message" 201 "$code"
else
  echo "  ✗ no in_progress request found for negar"; fail=$((fail+1))
fi

echo "== 9) license redeem (fetch a live plan2 code via admin) =="
curl -s -H "x-admin-token: $ADMIN_TOKEN" "$BASE/api/v1/admin/licenses" -o /tmp/r_al
code_to_redeem=$(cat /tmp/r_al | /home/z/.venv/bin/python3 -c "import sys,json; d=json.load(sys.stdin); print(next((l['code'] for l in d['data'] if l['planType']=='plan2' and l['status']=='unused'), ''))")
echo "     redeeming code: $code_to_redeem"
if [ -n "$code_to_redeem" ]; then
  code=$(curl -s -b "$J" -X POST "$BASE/api/v1/licenses/redeem" -H 'Content-Type: application/json' \
    -d "{\"code\":\"$code_to_redeem\"}" -o /tmp/r_red -w "%{http_code}"); chk "POST redeem" 200 "$code"
  redplans=$(cat /tmp/r_red | jget "d['user']['plans']"); echo "     negar plans after redeem: $redplans"
else
  echo "  ✗ no unused plan2 license found"; fail=$((fail+1))
fi

echo "== 10) admin =="
code=$(curl -s -o /dev/null -w "%{http_code}" "$BASE/api/v1/admin/licenses"); chk "GET admin/licenses NO token" 401 "$code"
code=$(curl -s -o /tmp/r_al -w "%{http_code}" -H "x-admin-token: $ADMIN_TOKEN" "$BASE/api/v1/admin/licenses"); chk "GET admin/licenses WITH token" 200 "$code"
code=$(curl -s -o /tmp/r_av -w "%{http_code}" -H "x-admin-token: $ADMIN_TOKEN" "$BASE/api/v1/admin/verifications"); chk "GET admin/verifications" 200 "$code"

echo "== 11) register new user =="
UNIQ="testuser$(date +%s)@gmail.com"
code=$(curl -s -c "$J.new" -X POST "$BASE/api/v1/auth/register" -H 'Content-Type: application/json' \
  -d "{\"name\":\"کاربر تست\",\"email\":\"$UNIQ\",\"password\":\"abcdef\",\"grade\":\"سایر\",\"goal\":\"هر دو\",\"skills\":[\"ریاضی\"],\"commitmentAccepted\":true}" \
  -o /tmp/r_reg -w "%{http_code}"); chk "POST /auth/register ($UNIQ)" 201 "$code"

echo "== 12) register duplicate (409) =="
code=$(curl -s -X POST "$BASE/api/v1/auth/register" -H 'Content-Type: application/json' \
  -d "{\"name\":\"کاربر تست\",\"email\":\"$UNIQ\",\"password\":\"abcdef\",\"grade\":\"سایر\",\"goal\":\"هر دو\",\"commitmentAccepted\":true}" \
  -o /dev/null -w "%{http_code}"); chk "register duplicate email -> 409" 409 "$code"

echo "== 13) logout =="
code=$(curl -s -b "$J" -X POST "$BASE/api/v1/auth/logout" -o /dev/null -w "%{http_code}"); chk "POST /auth/logout" 200 "$code"

echo ""
echo "RESULT: $pass passed, $fail failed"
exit $fail
