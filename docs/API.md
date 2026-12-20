# Local web API

Prefix paths with /api/v1. Browser requests use a same-origin session cookie. Native requests send an opaque bearer credential. x-resq-region chooses public data. x-resq-user is accepted only by the isolated test environment. Use Idempotency-Key on mutations. Error bodies include detail. HTTP 409 means review the latest version. See /docs on the API port for current identity, device, area, regional, thread and water contracts.

## Common and citizen

- GET /health, /ready → {status:"ok"}.
- GET /workspace → {id,name,role,region,language,consent,notifications,bookmarks:number[],responders:[{id,name}],organizations:[{id,name}],org_id:number|null}. PATCH /workspace {language?:"en"|"hi"|"mr",consent?:boolean,notifications?:boolean,bookmarks?:number[]} → same.
- GET /export → citizen drill data JSON. DELETE /workspace → {deleted:true} anonymizes that citizen's reports, removes evidence, clears preferences. Reuse of workspace is permitted.
- POST /feedback {kind:"feedback"|"abuse",message,consent?:boolean}. GET /notifications → [{id,created_at,message,read,report_id,alert_id}]. POST /notifications/read {} marks current workspace messages read.
- GET /shelters → [{id,name,region,location,lat,lng,capacity:number|null,verified,updated_at}]. Drill facilities only. POST /shelters (admin) {id?,name,location,lat,lng,capacity?:number|null,verified:boolean}.
- GET /alerts → published unexpired regional alerts (operator also sees drafts, cancelled and expired). Each {id,hazard,title,message,translations:{hi?:string,mr?:string},region,expires_at,status,version,created_at,updated_at}. POST /alerts (operator) {hazard,title,message,translations?,expires_at} → draft. POST /alerts/{id}/actions {version,action:"publish"|"correct"|"cancel"|"expire",note,title?,message?,translations?,expires_at?}. Correct applies immediately on human confirmation and requires title and message.
- Hazard names are flood, earthquake, landslide, cyclone, wildfire.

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

## Refresh events

WebSocket /events?workspace=citizen&region=Pune sends a refresh hint with a numeric cursor on connection and when the latest notification ID changes. No report evidence is carried in the frame. Fetch the current record list and GET /notifications?after=N to recover missed changes. The default notification page contains the most recent 100 entries. Use limit up to 500. Direct sockets use the API origin when configured, otherwise the web client polls through Next.
