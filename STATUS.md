# CK-NEXUS — สถานะปัจจุบัน (แหล่งความจริงชุดเดียว)

อัปเดตล่าสุด: 2026-12-09

## รอบงานล่าสุด

Merge 5 PR เมื่อ 2026-12-09: #347, #355, #362, #363, #466
main หลังรอบนี้: `44f4d5a150eab9e3f0e3d8eca50445c10121c7dc`

> main ขยับทุกครั้งที่มี merge ตัวเลขข้างบนจึงเก่าได้ทันที
> ค่าที่ถูกต้องที่สุดดูจาก `git log -1 origin/main`
> เอกสารนี้ไม่ผูกกับ main ตลอดไป — ผูกกับ "รอบงาน" ที่ระบุวันไว้

## สถานะ

- Production: **NO-GO**
- โค้ด: CI บน main ผ่าน (6 รอบล่าสุด success)
- กฎที่ผ่อนแล้วในรอบนี้: ตัด Copilot review ออกจาก required, ปิด strict up-to-date 2 ชั้น
- กฎที่คงไว้: ต้องมีคน approve 1 คน (ไม่ใช่คน push ล่าสุด), ต้องเคลียร์คอมเมนต์, required checks `test`, `preflight`, `attack-regression`, `Block deleted files`

## ตัวบล็อกที่ยังเหลือ

| # | เรื่อง | เจ้าของ | สถานะ |
|---|---|---|---|
| 1 | Q10 ต้องมีคนนอกรีวิวรายงาน exact subject | human | OPEN |
| 2 | Q11 ต้องมี `OPENAI_API_KEY` แบบ staging | human | OPEN |
| 3 | Q12 runner `cknexus-q12` offline (cgroup v2) | human | OPEN |
| 4 | Q13–Q16 หลักฐานผูก commit เก่า ต้องรันใหม่ | team | OPEN |
| 5 | 70 secret-detection findings จาก GitLab ยังไม่ triage | team | OPEN |
| 6 | PR ค้าง 99 อัน (draft 55, ชนกัน 36, check แดง 49) | team | OPEN |

## กติกา

- หลักฐานทุกชิ้นผูกกับ commit — merge อะไรใหม่ ต้องรันใหม่
- PR ที่ค้างเก็บไว้เป็นข้อมูลอ้างอิง ไม่ปิด เพื่อใช้พัฒนาต่อ
- กฎที่ผ่อนแล้วให้บันทึกวันที่มีผลไว้ด้านล่าง

## ประวัติการผ่อนกฎ

| วันที่ | กฎ | ก่อน | หลัง | เหตุผล |
|---|---|---|---|---|
| 2026-12-09 | copilot_code_review | บังคับทุก PR | ไม่บังคับ | API ตอบ 422 ACTOR_INELIGIBLE ทำให้ merge ไม่ได้เลย |
| 2026-12-09 | strict_required_status_checks_policy (ruleset) | true | false | main ขยับหลายครั้ง/วัน ทำให้ PR ชนกัน |
| 2026-12-09 | required_status_checks.strict (branch protection) | true | false | เหตุผลเดียวกัน |

## เอกสารประวัติ

ไฟล์ที่เคยอ้าง commit อื่น (`22edd1f`, `96dcd0f0`, `39f5c1ad`, `a55a8d36`, `8b27c83`) เป็นประวัติ ใช้ดูย้อนหลังเท่านั้น
