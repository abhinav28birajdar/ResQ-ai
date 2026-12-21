# Local web API

Prefix paths with /api/v1. Browser requests use a same-origin session cookie. Native requests send an opaque bearer credential. x-resq-region chooses public data. x-resq-user is accepted only by the isolated test environment. Use Idempotency-Key on mutations. Error bodies include detail. HTTP 409 means review the latest version. See /docs on the API port for current identity, device, area, regional, thread and water contracts.

## Common and citizen

- GET /health, /ready → {status:"ok"}.
- GET /workspace → {id,name,role,region,language,consent,notifications,bookmarks:number[],responders:[{id,name}],organizations:[{id,name}],org_id:number|null}. PATCH /workspace {language?:"en"|"hi"|"mr",consent?:boolean,notifications?:boolean,bookmarks?:number[]} → same.
- GET /export → citizen drill data JSON. DELETE /workspace → {deleted:true} anonymizes that citizen's reports, removes evidence, clears preferences. Reuse of workspace is permitted.
- POST /feedback {kind:"feedback"|"abuse",message,consent?:boolean}. GET /notifications → [{id,created_at,message,read,report_id,alert_id}]. POST /notifications/read {} marks current workspace messages read.
- GET /shelters → [{id,name,region,location,lat,lng,capacity:number|null,verified,updated_at}]. Drill facilities only. POST /shelters (admin) {id?,name,location,lat,lng,capacity?:number|null,verified:boolean}.
- GET /alerts → published unexpired regional alerts (operator also sees drafts, cancelled and expired). Each {id,hazard,title,message,translations:{hi?:string,mr?:string},region,expires_at,status,version,created_at,updated_at}. POST /alerts (operator) {hazard,title,message,translations?,expires_at} → draft. POST /alerts/{id}/actions {version,action:"publish"|"correct"|"cancel"|"expire",note,title?,message?,translations?,expires_at?}. Correct applies immediately on human confirmation and requires title and message.
- Hazard names are flood, earthquake, landslide, cyclone, wildfire, heat, drought and storm.

## Reports

GET /reports?status=&hazard=&since=&until=&bbox=west,south,east,north&limit=100&offset=0 (all filters optional) → full report array, citizen own, responder assigned, operator region. GET /reports/{id} → one. POST /reports {client_id:string,hazard,description,location?:string,lat?:number,lng?:number,accuracy?:number,captured_at?:string,people?:number,needs?:string[]} → one. Client ID must be stable, unique per report, 1–120 chars. Original report saved before attachments.

A report includes {id,client_id,hazard,description,location,lat,lng,accuracy,captured_at,people,needs,region,receipt,review,status,priority,version,responder_id,linked_id,created_at,updated_at,analysis:object|null,history:[{action,note,role,version,created_at}],evidence:[{id,type,expires_at,analysis:object|null}]}. Missing values are null. Status received → acknowledged → assigned → accepted → resolved, or cancelled. Priority low, medium, high, critical. POST /reports/{id}/actions {action,version,note:string,priority?,responder_id?,linked_id?,location?,lat?,lng?} → updated report. Note required (reason). Allowed actions

- Operator acknowledge (+priority), prioritize (+priority), assign (+responder_id), reassign (+responder_id), link (+linked_id), unlink, keep (+linked_id), flag, correct (+location, optional lat and lng), resolve, cancel, reopen, note.
- Assigned responder accept, note, handoff, resolve. Handoff returns to acknowledged. Citizen followup, request_cancel, dispute, correct (+location, optional lat and lng). Use followup or note to preserve a corrected transcript alongside original evidence.
- POST /reports/{id}/media multipart `file` field (PNG, JPEG, WebP, WAV, Ogg, WebM, MP4 audio, max 5 MiB) → evidence, idempotent by digest. GET /media/{evidence_id} → private bytes. Fetch with workspace headers, use a blob URL.

An operator's history also includes actor_id, the decision state and the original coordinates for receipt and correction events. Citizen views hide staff notes and peer links. Responder handoff returns only id and status, then the team loses access. Suspending a team with open assignments requires reassignment first.

## Relief

GET /relief → {organizations:[{id,name}],stock:[{id,org_id,item,quantity,committed,travel_minutes,capacity,compatible_with}],requests:[{id,org_id,report_id,item,quantity,status,accessible,committed,delivered,max_minutes,capacity,created_at}],reservations:[{id,stock_id,request_id,quantity,status,created_at}],movements:[{id,stock_id,action,delta,committed_delta,note,created_at}]}. Operator sees region, NGO sees own stock and approved demand only (report_id redacted), responder sees own requests only. Mutations as follows

- POST /stock (ngo) {item,delta:integer,note,travel_minutes?:integer,capacity?:integer,compatible_with?:string[]} → stock. Delta signed incoming pledge or reconciliation. Item free text, case insensitive. Capacity limits one reservation per request.
- POST /requests (operator or responder) {org_id,report_id?,item,quantity,max_minutes?,capacity?} → pending request. POST /requests/{id}/approve (operator) {accessible:boolean,note} → approved.
- GET /plan (ngo/operator) → {greedy:[...],optimized:[...]} where each row {request_id,stock_id:number|null,quantity,unmet,reason}. Read-only proposal.
- POST /reservations (ngo/operator) {request_id,stock_id,quantity,note} → reserved reservation. POST /reservations/{id}/actions (ngo/operator) {action:"deliver"|"release",note} → delivered or released. Exact quantity only.

## Administration

GET /admin → {audit:[{id,created_at,role,action,target,changes}],jobs:[{id,kind,status,attempts,error,updated_at}],feedback:[{id,kind,message,status,consent,created_at}],members:[{id,name,role,approved}],sources:[{id,name,status,updated_at}]}. POST /admin/{kind}/{id} {action,note} where kind/action are jobs/retry, feedback/close, members/approve, members/suspend, sources/enable or sources/disable. Source controls affect local analysis only. Admin cannot change admin membership or suspend citizen reporting.

Admin responses include regional notification counts by workspace role and read state, without message contents. Audit entries include the actor's numeric workspace ID. Moderation reasons are encrypted before storage and decoded for this view.

## Private check-ins and district board

The following routes exist only on the self-hosted API. All writes require an Idempotency-Key header. GET /neighbors returns private pairs for the signed-in resident and up to 100 visible district listings. Staff can review pending and published listings only for their district. No participant identifiers appear on the board.

- POST /neighbors/pair/invite and POST /neighbors/pair/join take a private single-use code of 32 lowercase hexadecimal characters and explicit consent. Generate it with a secure random source. Keep it out of links, logs and public posts. Invitations expire in one hour. Joined pairs expire 24 hours after joining.
- POST /neighbors/status/{id} accepts a status of ok, contact or close. Closing removes the pair for both participants.
- POST /neighbors/list takes a kind of need or offer and a category of water, bedding, transport or food. POST /neighbors/list/{id} accepts the staff actions publish and decline or the submitter action withdraw. Listings expire in 24 hours.

## Regional notifications and district messages

- POST /areas stores the selected tag and region. Supply both coordinates or neither. A current location requires recent capture time and expires after 15 minutes. GET /areas lists the user's active choices and DELETE /areas/{tag} removes a choice.
- GET /regional returns available in-app deliveries. POST /regional/{item}/{state} records received, opened or acknowledged. The delivery phase and revision distinguish reminders from corrections and cancellations.
- POST /routine updates the daily and weekly switches, local hour and quiet window. GET /routine reads them. POST /routine/register requires consent, language and a device token. DELETE /routine/register unlinks the device. GET /routine/history lists routine delivery attempts for the installation of the active session only. POST /routine/{identity}/observe confirms a current, provider-accepted routine item for that installation. A repeated observation preserves the original time. Withdrawal suppresses queued attempts and ends the receipt window. An installation cannot resume those attempts by opting back in. Never put a provider token in a URL.
- GET /threads shows conversations visible to the session. POST /threads requires category, region, language, text and confirmed=true. Use an unmapped region if the recipient is uncertain. POST /threads/{item}/posts also requires explicit confirmation and POST /threads/{item}/read marks the thread read. A private draft never creates a thread.

## Water

POST /water/calculate accepts area in square metres, rainfall in millimetres, efficiency from zero to one, measured capacity and fill in litres. Optional losses, demand and reserve are litres. Supply at most seven daily forecast rainfall values. For rectangle use length, width and depth in metres. For cylinder the width field holds the radius. Output includes spare capacity before collection, stored and overflowing volumes, cover, scenarios and daily closing balances.

POST /water/plans requires a citizen, an idempotency key, name, use, catchment, measurements and explicit confirmation. Optional reminder is a future timestamp with offset. GET /water/plans returns the remaining reminder time, cleared once queued. DELETE /water/plans/{item} removes an owned plan.

## Refresh events

WebSocket /events?workspace=citizen&region=Pune sends a refresh hint with a numeric cursor on connection and when the latest notification ID changes. No report evidence is carried in the frame. Fetch the current record list and GET /notifications?after=N to recover missed changes. The default notification page contains the most recent 100 entries. Use limit up to 500. Direct sockets use the API origin when configured, otherwise the web client polls through Next.
