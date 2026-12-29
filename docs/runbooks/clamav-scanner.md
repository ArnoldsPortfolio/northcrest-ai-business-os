# ClamAV scanner for chat files

Every photo, video and document sent in a chat is checked by ClamAV before it is saved. ClamAV runs as its own service. Think of it as a security guard at the door: the API hands over each file, waits for "clean", and refuses anything else.

## Behaviour

| Situation | Result |
|-----------|--------|
| Scanner says clean | File is saved, `scan_status = clean` |
| Scanner finds a virus | 422 "That file was blocked because it looks unsafe." Nothing is stored. `block_chat_file` is written to the action ledger |
| Scanner is down, slow or errors | 503 "We could not check that file for viruses right now." Nothing is stored |
| `CLAMAV_HOST` not set, local | File is saved as `unscanned` |
| `CLAMAV_HOST` not set, `NORTHCREST_ENV` is `staging` or `production` | 503 "File checking is not set up yet." unless `CHAT_FILES_ALLOW_UNSCANNED=1` |

## Add it on Railway (staging)

1. In the `northcrest-staging` project choose New, then Docker Image, and enter `clamav/clamav:stable`.
2. Add a volume mounted at `/var/lib/clamav` so the virus definitions survive a restart.
3. Set these variables on the ClamAV service: `CLAMD_CONF_StreamMaxLength=30M`, `CLAMD_CONF_MaxFileSize=30M`, `CLAMD_CONF_MaxScanSize=60M`. Videos can be 25 MB, and clamd refuses anything over its stream limit.
4. Do not give the service a public domain. Only the API needs to reach it.
5. On the API service set `CLAMAV_HOST` to the ClamAV service's private name (for example `clamav.railway.internal`) and `CLAMAV_PORT=3310`. These are not secrets, but set them in Railway, not in git.
6. Wait for the first start to finish downloading definitions (a few minutes; the service needs about 1 GB of memory). Redeploy the API.

## Check it works

- [ ] Attach a normal photo in a chat. It is added.
- [ ] Attach the standard EICAR test file (a text file holding the EICAR test string, harmless by design). It is refused with "looks unsafe".
- [ ] Stop the ClamAV service and attach a photo. It is refused with "could not check". Start it again.
- [ ] `SELECT scan_status, count(*) FROM chat_attachments GROUP BY 1` shows `clean` for new files. Files saved before this change show `unscanned`.

## Limits

- ClamAV only knows signatures it has downloaded. A clean result is not a guarantee.
- It scans the bytes the API received. It does not open password-protected archives (we do not accept archives at all).
- Files saved before the scanner existed stay `unscanned`.
