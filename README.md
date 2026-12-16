# FiBiz API

Free JSON API for Finnish business data. No signup, CORS enabled, 100 requests/day per IP.

Live: https://gigs.marginnotes.me/fiapi/

```
GET /fiapi/v1/company/0112038-9          # name, form, status, EU VAT id, address (PRH open data, CC BY 4.0)
GET /fiapi/v1/validate/ytunnus/0112038-9
GET /fiapi/v1/validate/iban/FI2112345600000785
GET /fiapi/v1/validate/viite/1234561
GET /fiapi/v1/validate/hetu/131052-308T  # checksum only, nothing stored
```

Auth: none. CORS: `Access-Control-Allow-Origin: *`.

```sh
curl https://gigs.marginnotes.me/fiapi/v1/company/0112038-9
```

Company data: [PRH open data](https://avoindata.prh.fi/) (CC BY 4.0). Code: MIT.

Self-host: `python3 server.py` (stdlib only, port 8101). Need higher limits? Open an issue.
