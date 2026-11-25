# Runbook: TLS / SSL Certificate Expired on Nginx
- **ID:** RB-004

## Symptom
Browsers block the site with `ERR_CERT_DATE_INVALID` and API clients fail TLS handshake with `certificate has expired`.

## Common Causes
1. Let's Encrypt Certbot auto-renewal timer failed or stopped.
2. Nginx was not reloaded after the certificate file was renewed on disk.

## Verification Commands
- `echo | openssl s_client -connect <domain>:443 2>/dev/null | openssl x509 -noout -dates`
- `systemctl status certbot.timer`
- `sudo certbot certificates`

## Fix
Run `sudo certbot renew --dry-run` to check renewal errors, then run `sudo certbot renew` followed by `sudo nginx -t && sudo systemctl reload nginx`.