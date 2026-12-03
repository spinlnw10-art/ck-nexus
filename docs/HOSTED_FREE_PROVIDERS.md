# Hosted Free AI Providers — วิธีเปิดใช้งานอย่างปลอดภัย

เอกสารนี้อธิบายวิธีเปิดใช้งาน hosted free AI providers (Groq, Gemini, Cerebras, …)
ใน CK-NEXUS โดย **ไม่ลดความปลอดภัย** และไม่ทำให้เกิดช่องโหว่ (SSRF / credential leak)

> ค่าเริ่มต้น = **fail-closed**: hosted routes ทั้งหมดถูกบล็อก
> ต้องเปิดใช้งานอย่างชัดเจน (opt-in) เท่านั้น

---

## 1. หลักการความปลอดภัย

- **Default deny**: ไม่ตั้งค่าใด ๆ → ใช้ได้เฉพาะ loopback endpoints (Ollama ฯลฯ)
- **ไม่เชื่อป้าย "free"**: provider ที่โฆษณา free tier ไม่ถือว่าฟรีจริงจนกว่าจะยืนยันโควต้า/บิลลิ่ง
- **Cost class**: เฉพาะ `cost_class="verified_free"` (ยืนยันแล้ว) เท่านั้นที่อนุญาต
- **Trusted host allowlist**: ส่ง credential ไปยัง host ที่อนุมัติเท่านั้น (ป้องกัน SSRF/exfiltration)
- **ไม่ใส่ key ใน URL**: Gemini ใช้ header `x-goog-api-key`
- **ไม่ตาม redirect**: คำขอที่มี credential ไม่ follow redirect

---

## 2. วิธีเปิดใช้งาน (3 ขั้นตอน)

### ขั้นที่ 1 — ยืนยันโควต้าฟรีของค่ายที่ต้องการ

ก่อนเปิด ต้องตรวจสอบใน console อย่างเป็นทางการของค่ายนั้น ๆ ว่า:
- มี free tier / free quota จริง
- ทราบ rate limit (RPM/TPM/RPD) และ model ที่รองรับ
- ตั้ง hard spending limit / budget alert (ถ้าค่ายรองรับ)

**อย่า** เปิด provider ที่ยังไม่ยืนยัน — ถือเป็น `unknown` → บล็อก

### ขั้นที่ 2 — ตั้งค่า environment

```bash
# เปิด opt-in (ค่าเริ่มต้น off)
export CKNEXUS_PROVIDER_ALLOW_CLOUD=true

# (ไม่บังคับ) เพิ่ม host ที่อนุมัติเอง (comma-separated)
export CKNEXUS_HOSTED_FREE_HOST_ALLOWLIST=custom.example.com,another.example.com
```

### ขั้นที่ 3 — กำหนด provider ด้วย cost_class ที่ยืนยันแล้ว

ผ่าน `CKNEXUS_LLM_KEYS` (JSON) โดยระบุ `free: true` และ `cost_class: "verified_free"`:

```bash
export CKNEXUS_LLM_KEYS='[
  {"id":"groq-1","env_var":"GROQ_API_KEY","base_url":"https://api.groq.com/openai/v1","model":"llama-3.3-70b-versatile","free":true,"cost_class":"verified_free"}
]'
export GROQ_API_KEY=sk-...
```

หรือใช้ auto-discover (provider ที่มี env var ตั้งค่าแล้ว) — แต่ auto-discover ทั้งหมดมี `free=false` ตามค่าเริ่มต้น
จึงต้องใช้ `CKNEXUS_LLM_KEYS` สำหรับ hosted ที่ต้องการเปิด

---

## 3. การตรวจสอบ (Evidence)

รัน probe เพื่อยืนยัน:

```bash
node ai-gateway.mjs --chat --push
```

ผลลัพธ์ที่คาดหวัง (เมื่อ opt-in + key ถูกต้อง):
- `configured` > 0
- `ok` > 0
- `chat_ok` > 0

สถานะ pool:

```bash
python ai_provider_manager.py status
```

ต้องเห็น provider ที่เปิดเป็น `healthy` และไม่เป็น `free_fallback`

---

## 4. สิ่งที่ถูกบล็อก (Fail-Closed)

| เงื่อนไข | ผล |
|---|---|
| ไม่ตั้ง `CKNEXUS_PROVIDER_ALLOW_CLOUD` | hosted ทั้งหมดถูกบล็อก |
| `free=false` | บล็อก |
| `cost_class != "verified_free"` | บล็อก |
| host ไม่อยู่ใน allowlist | บล็อก (ป้องกัน exfiltration) |
| base_url ใช้ http บน non-loopback | ปฏิเสธตั้งแต่ `from_mapping` |
| base_url มี user info / query / fragment | ปฏิเสธตั้งแต่ `from_mapping` |

---

## 5. การทดสอบอัตโนมัติ

```bash
.venv/bin/python -m pytest creator_app/credentials/tests/test_keypool_hosted_security.py -q
```

ครอบคลุม:
- SSRF base_url validation (http non-loopback, missing host, user info, query, fragment, scheme ผิด)
- cost_class validation
- opt-in default deny
- opt-in allow เมื่อ verified_free + trusted host
- opt-in deny เมื่อ untrusted host / non-verified cost_class / not free
- host allowlist ผ่าน env
- loopback ยังใช้ได้โดยไม่ต้อง opt-in
- from_environment ปฏิเสธ URL ไม่ปลอดภัย

---

## 6. ข้อจำกัด

- โควต้าฟรีของค่ายต่าง ๆ เปลี่ยนแปลงได้ — ต้อง re-verify เป็นระยะ
- ห้ามตั้ง `CKNEXUS_PROVIDER_ALLOW_CLOUD=true` โดยไม่ยืนยันโควต้า (เสี่ยงค่าใช้จ่าย)
- ห้าม commit key/secret ลง repo — ใช้ `.env` (gitignored) หรือ Settings → Secrets
- Production ต้องมี independent review + owner approval ก่อน deploy (ดู `RELEASE_STATUS.md`)
