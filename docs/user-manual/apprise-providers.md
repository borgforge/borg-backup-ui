# Apprise 2.4.0 providers / Anbieter (#764, #749)

This package exposes **193 providers** through Settings > Notifications. The
existing base-package strategy is retained; optional dependencies from
`all-plugins` are not added. Search by provider name or URL scheme to select a
provider. The generic URL entry remains available.

Dieses Paket bietet **193 Anbieter** unter Einstellungen > Benachrichtigungen.
Die bisherige Paketstrategie bleibt bestehen; optionale Abhängigkeiten aus
`all-plugins` werden nicht ergänzt. Suche nach Anbietername oder URL-Schema,
um einen Anbieter auszuwählen. Die generische URL-Eingabe bleibt verfügbar.

New since 1.13.1 / Neu seit 1.13.1: **AMQP, Better Stack, Delta Chat, GitHub,
GoAlert, Gorush, LFG Alarm, Mobile Message, OneBot, Simplepush, Squadcast, Telnyx,
WPUSH, YouLMK, Zalo, Zoho Cliq, ilert, incident.io**.

New in 2.2.0 / Neu in 2.2.0: **CM.com, FireHydrant, Groundmail, Gupshup,
Infobip, KakaoTalk, Kaleyra, Nostr, SMSTunnel, Telesign, Whapi.Cloud and xMatters**.
**Burst SMS** is now displayed as **Kudosity**; existing `burstsms://` URLs remain
supported, with `kudosity://` available as an additional alias. Existing profiles
and secrets do not need migration.

**Burst SMS** wird jetzt als **Kudosity** angezeigt. Bestehende `burstsms://`-URLs
bleiben gültig; `kudosity://` kommt als zusätzliches Schema hinzu. Bestehende
Profile und Secrets benötigen keine Migration.

Removed in 2.1.0 / In 2.1.0 entfallen: **Amazon Chime** (`chime://`). Existing
profiles show a reconfiguration warning; saved settings and secrets are kept.
Choose another provider to restore delivery. **NotificationAPI** (`napi://`,
`notificationapi://`) remains retired; use new Pingram credentials or another
provider. Changing only the URL scheme is not sufficient.

Bestehende Chime-Profile erhalten einen Hinweis zur Neueinrichtung mit einem
anderen Anbieter. Einstellungen und Secrets bleiben erhalten. NotificationAPI
bleibt eingestellt; dafür sind neue Pingram-Zugangsdaten oder ein anderer
Anbieter nötig. Ein bloßer Wechsel des URL-Schemas reicht nicht aus.

The following providers are **not available in the base bundle**, as before:
MQTT, XMPP, Growl, SMPP, blink(1), Session Open Group Server,
Vapid Web Push, Firebase Cloud Messaging and platform-dependent GNOME, DBus,
GLib, macOS and Windows desktop notifications. Some optional features of listed
providers, such as encrypted Bark payloads or PGP email, also need extra packages.

Diese optionalen Anbieter und Zusatzfunktionen gehören wie bisher **nicht zum
Basispaket**. Die Anzahl verfügbarer Anbieter ist keine Zusicherung, dass alle
optionalen Funktionen eines Anbieters ohne weitere Abhängigkeiten verfügbar sind.

Apprise 2 validates URL options more strictly. Legacy PGP email options
`use_pgp` / `pgpkey` were replaced by `pgp_mode` / `pgppub`; PGP dependencies
remain optional and are not bundled. No saved URLs or credentials are rewritten.
For ntfy with an explicit host, `ntfy://` uses HTTP and `ntfys://` uses HTTPS,
just as before. For token-authenticated ntfy.sh use
`ntfys://{token}@ntfy.sh/{topic}` with your `tk_` token; do not post real tokens
in logs or support requests.

Apprise 2 prüft URL-Optionen strenger. Die bisherigen PGP-Mail-Optionen
`use_pgp` / `pgpkey` wurden durch `pgp_mode` / `pgppub` ersetzt; die optionalen
PGP-Abhängigkeiten sind weiterhin nicht enthalten. Gespeicherte URLs und
Zugangsdaten werden nicht automatisch verändert. Bei ntfy mit explizitem Host
steht `ntfy://` wie bisher für HTTP und `ntfys://` für HTTPS. Für ntfy.sh mit
Token verwenden Sie `ntfys://{token}@ntfy.sh/{topic}` mit Ihrem `tk_`-Token.
Echte Tokens gehören nicht in Logs oder Support-Anfragen.

Source / Quelle: runtime discovery against the hash-pinned bundle; version-bound
inventory in `plugin/apprise-providers.json`. No external service credentials are
used to produce this inventory. Compatibility changes: upstream releases
[v2.0.0](https://github.com/caronc/apprise/releases/tag/v2.0.0) and
[v2.1.0](https://github.com/caronc/apprise/releases/tag/v2.1.0) and
[v2.2.0](https://github.com/caronc/apprise/releases/tag/v2.2.0),
[v2.3.0](https://github.com/caronc/apprise/releases/tag/v2.3.0) and
[v2.4.0](https://github.com/caronc/apprise/releases/tag/v2.4.0).

## Upgrade from 2.2 / Upgrade von 2.2

The bundle now offers 193 providers. Additions include AWS End User Messaging
Social (WhatsApp), Azure Communication Services, Bale, Instagram, Notify!,
OpsiMate, anypush, CallMeBot, CallMeMCP, CUPS Printer, IPP Printer, MAX,
NextMsg, Notifly, Opush, Sparetext, Taskade, Teltonika, textbee, Vikunja,
VK, WAHA and WirePusher. Revolt is displayed as Stoat; `revolt://` remains
supported. This inventory covers the existing base bundle, not optional extras.

Das Paket bietet jetzt 193 Anbieter, unter anderem die oben genannten neuen
Dienste. Revolt heißt in der Auswahl jetzt Stoat; `revolt://` bleibt gültig.
Der Paketumfang bleibt auf die bisherigen Basis-Abhängigkeiten beschränkt.

**Before upgrading:** review native HTTP(S) webhooks, especially self-hosted
Apprise API and Mattermost. Since 2.3, those raw URLs are no longer recognized;
LaMetric and Workflows native URLs are also more restrictive. After upgrading,
Settings > Notifications checks every saved profile, including disabled ones,
without sending notifications or changing files. A profile needing attention
shows a warning. Missing secrets, unavailable runtimes and providers requiring
optional dependencies are distinguished from rejected URLs. Validation only
checks parsing; it does not prove delivery or credentials.

**Vor dem Upgrade:** Prüfen Sie native HTTP(S)-Webhooks, insbesondere für
selbst gehostete Apprise-API- und Mattermost-Server. Seit 2.3 werden diese URLs
nicht mehr automatisch erkannt; auch native LaMetric- und Workflows-URLs
werden strenger geprüft. Nach dem Upgrade prüft Einstellungen >
Benachrichtigungen alle gespeicherten Profile, auch deaktivierte, ohne Versand
oder Dateiänderungen. Betroffene Profile zeigen eine Warnung. Fehlende Secrets,
fehlende Laufzeit oder optionale Anbieter werden von abgelehnten URLs
unterschieden. Eine gültige URL bestätigt weder Erreichbarkeit noch Zugangsdaten.

To correct a profile, select its provider and consult its linked URL guide.
Use its canonical Apprise URL and retain HTTP/HTTPS, host, port, reverse-proxy
prefix, authentication, recipients and query options. For simple endpoints only:

| Original endpoint / Bisheriger Endpunkt | Explicit correction / Ausdrückliche Korrektur |
| --- | --- |
| `https://host.example/notify/TOKEN` | `apprises://host.example/TOKEN?version=1` |
| `https://host.example/hooks/TOKEN` | `mmosts://host.example/TOKEN` |

These are examples, not automatic rewrite rules. `apprise://` and `mmost://`
use HTTP; their `s` variants use HTTPS. For an Apprise API `/notify/TOKEN`
endpoint keep `version=1`; do not rely on the canonical URL's version-2 default.
Validate the corrected draft, send an explicit test to the intended destination,
then save it. The original URL remains authoritative until you save a replacement.
Selecting a new template does not retrieve the old secret; re-enter required
private fields. Older saved templates remain selectable, including Pushed's
former `@` target separator; select a current template deliberately when correcting
one. Do not retry failed delivery blindly, since remote delivery can be uncertain.

Die Beispiele sind keine automatischen Ersetzungsregeln. `apprise://` und
`mmost://` verwenden HTTP, die Varianten mit `s` HTTPS. Bei Apprise API mit
`/notify/TOKEN` muss `version=1` erhalten bleiben. Prüfen Sie beim Bearbeiten
auch Port, Proxy-Pfad, Anmeldung, Empfänger und Optionen. Validieren Sie den
Entwurf, senden Sie ausdrücklich eine Testnachricht an das gewünschte Ziel und
speichern Sie erst danach. Bis zum Speichern bleibt das vorhandene Secret
maßgeblich. Eine neue Vorlage liest keine Secrets aus; private Felder müssen
neu eingegeben werden. Alte gespeicherte Vorlagen bleiben auswählbar, auch
Pusheds früheres `@`-Trennzeichen. Wählen Sie eine aktuelle Vorlage bewusst aus.
Wiederholen Sie fehlgeschlagene Sendungen nicht blind, da eine Zustellung beim
Anbieter trotz unklarem Ergebnis erfolgt sein kann.

Profile IDs, event selection, job/default references, timeouts, retries and
secret files are retained. Nothing is silently disabled or migrated. Resolve
warnings for active profiles and verify real delivery before accepting the upgrade.

Profil-IDs, Ereignisauswahl, Job-/Standardreferenzen, Zeitlimits, Wiederholungen
und Secret-Dateien bleiben erhalten. Es gibt keine automatische Deaktivierung
oder Datenmigration. Beheben Sie Warnungen aktiver Profile und prüfen Sie den
echten Versand vor der Abnahme des Upgrades.

| Provider / Anbieter | URL schemes / URL-Schemata |
| --- | --- |
| 46elks | `46elks://`, `elks://` |
| 800.com | `eight00com://` |
| Africas Talking | `atalk://` |
| AMQP | `amqp://`, `amqps://` |
| anypush | `anypush://` |
| Apprise API | `apprise://`, `apprises://` |
| Aprs | `aprs://` |
| AWS End User Messaging Social (WhatsApp) | `awswhatsapp://` |
| AWS Simple Email Service (SES) | `ses://` |
| AWS Simple Notification Service (SNS) | `sns://` |
| Azure Communication Services | `acs://` |
| Bale | `bale://` |
| Bark | `bark://`, `barks://` |
| Better Stack | `betterstack://` |
| BlueSky | `bluesky://`, `bsky://` |
| Brevo | `brevo://` |
| BulkSMS | `bulksms://` |
| BulkVS | `bulkvs://` |
| CallMeBot | `callmebot://` |
| CallMeMCP | `callmemcp://` |
| Chanify | `chanify://` |
| Cisco Webex Teams | `webex://`, `wxteams://` |
| Clickatell | `clickatell://` |
| ClickSend | `clicksend://` |
| CM.com | `cm://` |
| CUPS Printer | `cups://`, `cupss://` |
| D7 Networks | `d7sms://` |
| Dapnet | `dapnet://` |
| Delta Chat | `deltachat://`, `deltachats://` |
| DingTalk | `dingtalk://` |
| Discord | `discord://` |
| Dot. | `dot://` |
| E-Mail | `mailto://`, `mailtos://` |
| Emby | `emby://`, `embys://` |
| Enigma2 | `enigma2://`, `enigma2s://` |
| Evolution API | `evolution://`, `evolutions://` |
| Exotel | `exotel://` |
| Feishu | `feishu://` |
| FireHydrant | `firehydrant://` |
| Flock | `flock://` |
| Flowtriq | `flowtriq://`, `flowtriqs://` |
| Fluxer | `fluxer://`, `fluxers://` |
| Form | `form://`, `forms://` |
| Free-Mobile | `freemobile://` |
| GitHub | `github://` |
| GoAlert | `goalert://`, `goalerts://` |
| Google Chat | `gchat://` |
| Gorush | `gorush://`, `gorushs://` |
| Gotify | `gotify://`, `gotifys://` |
| Groundmail | `groundmail://` |
| GroupMe | `groupme://` |
| Guilded | `guilded://` |
| Gupshup | `gupshup://` |
| HomeAssistant | `hassio://`, `hassios://` |
| httpSMS | `httpsms://` |
| HumHub | `humhub://`, `humhubs://` |
| IFTTT | `ifttt://` |
| ilert | `ilert://` |
| incident.io | `incidentio://` |
| Infobip | `infobip://` |
| Instagram | `instagram://` |
| IPP Printer | `ipp://`, `ipps://` |
| IRC | `irc://`, `ircs://` |
| Jellyfin | `jellyfin://`, `jellyfins://` |
| Jira | `jira://` |
| Join | `join://` |
| JSON | `json://`, `jsons://` |
| KakaoTalk | `kakao://`, `kakaotalk://` |
| Kaleyra | `kaleyra://`, `klr://` |
| Kavenegar | `kavenegar://` |
| Kodi/XBMC | `kodi://`, `kodis://`, `xbmc://`, `xbmcs://` |
| Kook | `kook://` |
| Kudosity | `burstsms://`, `kudosity://` |
| Kumulos | `kumulos://` |
| LaMetric | `lametric://`, `lametrics://` |
| Lark (Feishu) | `lark://` |
| Lauther | `lauther://` |
| LFG Alarm | `lfg://` |
| Line | `line://` |
| MailerSend | `mailersend://` |
| Mailgun | `mailgun://` |
| Mastodon | `mastodon://`, `mastodons://`, `toot://`, `toots://` |
| Matrix | `matrix://`, `matrixs://` |
| Mattermost | `mmost://`, `mmosts://` |
| MAX | `max://` |
| MessageBird | `msgbird://` |
| Misskey | `misskey://`, `misskeys://` |
| Mobile Message | `mobilemessage://`, `mobilemsg://` |
| MSG91 | `msg91://` |
| Nextcloud | `ncloud://`, `nclouds://` |
| Nextcloud Talk | `nctalk://`, `nctalks://` |
| NextMsg | `nextmsg://` |
| Nostr | `nostr://` |
| Notica | `notica://`, `noticas://` |
| Notifiarr | `notifiarr://` |
| Notifico | `notifico://`, `notificos://` |
| Notifly | `notifly://` |
| Notify! | `notifyapp://` |
| Notifyre | `notifyre://` |
| ntfy | `ntfy://`, `ntfys://` |
| Octopush | `octopush://` |
| Office 365 | `azure://`, `o365://` |
| OneBot | `onebot://`, `onebots://` |
| OneSignal | `onesignal://` |
| Opsgenie | `opsgenie://` |
| OpsiMate | `opsimate://`, `opsimates://` |
| Opush | `opush://` |
| Pager Duty | `pagerduty://` |
| PagerTree | `pagertree://` |
| Parse Platform | `parsep://`, `parseps://` |
| Pinglet | `pinglet://`, `pinglets://` |
| Pingram | `pingram://` |
| Plivo | `plivo://` |
| Postmark | `postmark://` |
| Power Automate / Workflows (for MSTeams) | `workflow://`, `workflows://` |
| Prowl | `prowl://` |
| Pushbullet | `pbul://` |
| PushDeer | `pushdeer://`, `pushdeers://` |
| Pushed | `pushed://` |
| Pushjet | `pjet://`, `pjets://` |
| PushMe | `pushme://` |
| Pushover | `pover://` |
| Pushplus | `pushplus://`, `wecom://` |
| Pushsafer | `psafer://`, `psafers://` |
| PushWard | `pushward://` |
| Pushy | `pushy://` |
| QQ Push | `qq://` |
| Reddit | `reddit://` |
| Remote Syslog | `rsyslog://` |
| Resend | `resend://` |
| RingCentral | `ringc://` |
| Rocket.Chat | `rocket://`, `rockets://` |
| Ryver | `ryver://` |
| SendGrid | `sendgrid://` |
| SendPulse | `sendpulse://` |
| ServerChan | `schan://` |
| SerwerSMS | `serwersms://` |
| seven | `seven://` |
| Signal API | `signal://`, `signals://` |
| Signalgrid | `signalgrid://` |
| SIGNL4 | `signl4://` |
| Simplepush | `simplepush://`, `spush://` |
| Sinch | `sinch://` |
| Slack | `slack://` |
| SMS Eagle | `smseagle://`, `smseagles://` |
| SMS Manager | `smsmanager://`, `smsmgr://` |
| SMSC | `smsc://` |
| SMSTunnel | `smstunnel://` |
| SMTP2Go | `smtp2go://` |
| Société Française du Radiotéléphone | `sfr://` |
| Sparetext | `sparetext://`, `sparetexts://` |
| SparkPost | `sparkpost://` |
| Spike.sh | `spike://` |
| Splunk On-Call | `splunk://`, `victorops://` |
| SpugPush | `spugpush://` |
| Squadcast | `squadcast://` |
| Stackfield | `stackfield://` |
| Stoat | `revolt://`, `revolts://`, `stoat://`, `stoats://` |
| Streamlabs | `strmlabs://` |
| Synology Chat | `synology://`, `synologys://` |
| Syslog | `syslog://` |
| Taskade | `taskade://` |
| Techulus Push | `push://` |
| Telegram | `telegram://`, `tgram://` |
| Telesign | `telesign://` |
| Telnyx | `telnyx://` |
| Teltonika | `teltonika://`, `teltonikas://` |
| textbee | `textbee://` |
| Threema Gateway | `threema://` |
| Trigv | `trigv://`, `trigvs://` |
| Twilio | `twilio://` |
| Twist | `twist://` |
| Twitter | `tweet://`, `twitter://`, `x://` |
| Viber | `viber://` |
| Vikunja | `vikunja://`, `vikunjas://` |
| VK (Vkontakte) | `vk://` |
| VoIPms | `voipms://` |
| Vonage | `nexmo://`, `vonage://` |
| WAHA | `waha://`, `wahas://` |
| WeChat (WeCom) | `wechat://` |
| WeCom Bot | `wecombot://` |
| Whapi.Cloud | `whapi://` |
| WhatsApp | `whatsapp://` |
| WirePusher | `wirepusher://` |
| WPUSH | `wpush://` |
| WxPusher | `wxpusher://` |
| xMatters | `xmatters://` |
| XML | `xml://`, `xmls://` |
| YouLMK | `youlmk://` |
| Zalo | `zalo://` |
| Zoho Cliq | `cliq://`, `zcliq://`, `zohocliq://` |
| Zoom | `zoom://` |
| Zulip | `zulip://` |
