# GHE: Graph Harness Engineering สำหรับ AI Agent (ฉบับ 2)

ฉบับ 29 ธันวาคม 2026 · เป็นข้อเสนอด้านการออกแบบ ยังไม่ได้ทดสอบกับ qwen3.5-4b

## 1. สรุป

GHE คือการออกแบบ **กราฟ** (งานอะไรขึ้นกับงานใด ความรู้ใดเชื่อมกัน) และ **harness** (โค้ดที่ควบคุมให้ Agent ทำงานอย่างปลอดภัยและตรวจสอบได้) คำว่า Graph Harness Engineering เป็นชื่อที่เอกสารนี้ใช้รวมสองแนวคิด ไม่ใช่มาตรฐานอุตสาหกรรม [งานสำรวจ](https://arxiv.org/pdf/2608.21156)แยก Harness Engineering ออกจาก Graph Engineering

แบ่งหน้าที่: **GHE คือวิธีสร้างระบบ ProofLoop คือกฎการเรียนรู้ที่ระบบบังคับใช้**

ข้อเสนอหลัก: เริ่มด้วย Hermes ตัวเดียว ใช้ Postgres เป็นข้อมูลหลัก Neo4j และ Qdrant เป็นดัชนีที่สร้างใหม่ได้ และยังไม่ต้องใช้ LangGraph

## 2. สี่ชั้นของระบบ

| ชั้น | คำถามที่ตอบ | ตัวอย่าง |
| --- | --- | --- |
| Model | คิดและสร้างข้อความอย่างไร | qwen3.5-4b บน llama-server |
| Harness | ใช้เครื่องมืออะไรได้ จำอะไร หยุดเมื่อไร | สิทธิ์ log การตรวจผล |
| Loop | ลอง ตรวจ และแก้อย่างไร | Build → Verify → ลองใหม่ |
| Graph | งานใดขึ้นกับงานใด | dependency ของ task, ความสัมพันธ์ของ lesson |

งานที่ยาวกว่าหนึ่ง context window ต้องมีสิ่งส่งต่อที่ชัดเจน ([Anthropic](https://anthropic.com/engineering/effective-harnesses-for-long-running-agents))

## 3. สถาปัตยกรรม

| ส่วน | หน้าที่ | ข้อมูลที่เป็นเจ้าของ |
| --- | --- | --- |
| Harness (Python) | เลือกงาน เรียก Hermes รัน test บังคับกติกา | ไม่เก็บสถานะในตัว |
| Hermes | คิดย่อยและเรียกเครื่องมือใน sandbox | session ชั่วคราว |
| Postgres (appdb) | task, job, trace, lesson | ข้อมูลหลักทั้งหมด |
| Neo4j | สำเนาความสัมพันธ์สำหรับสืบค้น | ไม่เป็นเจ้าของ |
| Qdrant | ค้น lesson ที่ความหมายใกล้กัน | ไม่เป็นเจ้าของ |
| SearXNG, Firecrawl | ค้นและอ่านแหล่งข้อมูล | ไม่มี |
| Open WebUI | หน้าจอแชต | ประวัติแชต |

ใช้ `id` เดียวกันทุกฐานข้อมูล

**สถานะจริงของเครื่องตอนนี้:** llama-server, Hermes และ opencode รันอยู่ใน WSL เดียวกัน นอก Docker ส่วนฐานข้อมูล, MCP และ Open WebUI รันจาก compose file สิ่งที่ยังไม่มีคือ harness ซึ่งจะรันใน WSL เช่นกัน

Open WebUI ต่อ llama-server ตรง แชตจึงไม่ผ่าน harness ระยะแรกให้สั่งงานผ่าน harness ใน terminal การ[ต่อ Open WebUI กับ Hermes](https://docs.openwebui.com/getting-started/quick-start/connect-an-agent/hermes-agent/)ทำภายหลังได้

Hermes สำหรับ GHE ใช้ profile แยกชื่อ `proofloop` ส่วน opencode อยู่นอกการควบคุมของ harness จึงให้ปิดระหว่างรัน job

## 4. LangGraph กับ Neo4j

สองตัวนี้ต่างประเภทกัน LangGraph รัน workflow ส่วน Neo4j เก็บกราฟ

| มิติ | LangGraph | Neo4j |
| --- | --- | --- |
| บทบาท | รัน node และเลือกเส้นทาง | เก็บ node และความสัมพันธ์ |
| ความยืดหยุ่น | ชนิด node อยู่ในโค้ด แต่แตกงานตอนรันได้ ([Graph API](https://docs.langchain.com/oss/langgraph/graph-api)) | แก้แผนเป็นข้อมูลได้ แต่ต้องมีโค้ดรองรับ |
| บันทึก state | checkpointer ([Persistence](https://docs.langchain.com/oss/python/langgraph/persistence)) แบบ in-memory จะหาย | ต้องออกแบบและบันทึกเอง |
| คนอนุมัติ | interrupt ([Interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)) | ทำใน harness |
| กันวนลูป | [recursion limit](https://docs.langchain.com/oss/javascript/langgraph/errors/GRAPH_RECURSION_LIMIT.md) | ทำใน harness |

เพิ่ม LangGraph เมื่อต้องบังคับลำดับหรือจุดอนุมัติที่ harness เดิมทำได้ไม่ดีพอ Neo4j Community ไม่มี online backup และ clustering ([Manual](https://neo4j.com/docs/operations-manual/current/introduction/index.html))

## 5. Data model

ตารางหลักใน Postgres: `job`, `task`, `task_dep`, `trace` (เพิ่มได้อย่างเดียว), `lesson` คำสั่งสร้างอยู่ใน `schema.sql`

สถานะ task: `PENDING → RUNNING → VERIFYING → DONE` และทางแยก `WAITING_APPROVAL`, `FAILED`, `ESCALATED`

จำนวนความล้มเหลวนับที่ `job.fail_count` การเปลี่ยน job pack จึงไม่ทำให้นับใหม่

กราฟใน Neo4j (ระยะหลัง): node `Goal`, `Task`, `Skill`, `Run`, `Lesson`, `Source` และความสัมพันธ์ `PART_OF`, `DEPENDS_ON`, `USES`, `ATTEMPT_OF`, `LEARNED_FROM`, `APPLIES_TO`, `CITES`

เมื่อมีหลาย task ให้ใช้คำสั่งต่อไปนี้ (ยังไม่ได้รันกับฐานข้อมูลจริง)

```sql
-- เพิ่ม dependency โดยไม่ให้เกิดวงวน ($1 ต้องรอ $2)
WITH RECURSIVE r(id) AS (
  SELECT $2::text
  UNION
  SELECT d.depends_on FROM task_dep d JOIN r ON d.task_id = r.id
)
INSERT INTO task_dep SELECT $1, $2
WHERE NOT EXISTS (SELECT 1 FROM r WHERE id = $1);

-- หยิบงานที่พร้อมทำ
UPDATE task SET status = 'RUNNING', attempt = attempt + 1
WHERE id = (
  SELECT t.id FROM task t
  WHERE t.status = 'PENDING' AND NOT EXISTS (
    SELECT 1 FROM task_dep d JOIN task p ON p.id = d.depends_on
    WHERE d.task_id = t.id AND p.status <> 'DONE')
  ORDER BY t.priority DESC LIMIT 1
  FOR UPDATE SKIP LOCKED)
RETURNING *;
```

**การกู้งานค้าง:** มี harness ตัวเดียว (คุมด้วย advisory lock) เมื่อเริ่มทำงานจึงคืนงาน `RUNNING` และ `VERIFYING` ได้ทันที แล้วตรวจผลก่อนลองใหม่ ถ้าจะมีหลาย worker ต้องเพิ่ม heartbeat ที่อัปเดตระหว่างทำงานก่อน

## 6. วงจรการทำงาน

**Frame → Recall → Route → Research → Plan → Build → Verify → Review → Learn** โดยมี Guard คุมตลอด job pack เลือกว่าใช้ขั้นใด (ดู ProofLoop)

| ProofLoop | ส่วนใน GHE |
| --- | --- |
| Controller | Harness |
| Job pack | แม่แบบ task graph (YAML) |
| Frame | `spec.md` |
| Recall | Qdrant ค้น แล้วตรวจสถานะใน Postgres |
| Route | กฎในโค้ด ถ้าไม่ชัดให้คนเลือก |
| Verify | harness รัน test เอง |
| Review | คนหรือโมเดลที่ใหญ่กว่า |
| Learn | Postgres ก่อน แล้วจึง Qdrant และ Neo4j |

## 7. กติกาของ Harness

- จำกัดเวลา จำนวนขั้น และจำนวนครั้งที่ลองใหม่
- ล้มเหลวสองครั้งใน job เดียว ให้หยุดและส่งต่อคน
- ตรวจจับการทำซ้ำแบบเดิมและ error เดิม
- Agent เข้าฐานข้อมูลได้แบบอ่านอย่างเดียว: บัญชี `agent_ro`, `QDRANT_READ_ONLY=true`, `NEO4J_READ_ONLY=true` ([Neo4j MCP](https://github.com/neo4j-contrib/mcp-neo4j/blob/main/servers/mcp-neo4j-cypher/README.md))
- test และ controller ต้องอยู่ในที่ที่ Agent แก้ไม่ได้
- ปิดหรือกั้นการเขียน memory และ skill ของ Hermes
- ขออนุมัติก่อนติดตั้ง package ลบข้อมูล ส่งข้อมูลออก หรือทำสิ่งที่ย้อนกลับไม่ได้
- เนื้อหาจากเว็บเป็นข้อมูล ไม่ใช่คำสั่ง

ข้อจำกัดที่ยังเหลือ: Hermes ใช้ terminal ใน container ได้ แต่ opencode และโปรแกรมอื่นใน WSL ทำงานด้วยสิทธิ์ผู้ใช้ของคุณ จึงอ่าน `.env` แก้ test และเข้าถึง port บน localhost ได้ (Qdrant ไม่มีรหัสผ่าน) กติกาข้างบนจึงคุมเฉพาะงานที่รันผ่าน harness

## 8. โมเดลเล็กและ GPU 4 GB

- **ความเสี่ยงใหญ่:** [Hermes ต้องการ context อย่างน้อย 64,000 token](https://hermesagent.com/docs/integrations/providers) ต้องวัดความเร็วและหน่วยความจำก่อนสร้างส่วนอื่น
- ส่งครั้งละ task เดียว เปิดเฉพาะเครื่องมือที่ต้องใช้
- งานตายตัวให้โค้ดทำ ไม่ให้ LLM คิด
- lesson ภาษาไทยต้องทดสอบ embedding แบบ multilingual เพราะ all-MiniLM-L6-v2 เน้นภาษาอังกฤษ

## 9. แผนและตัวชี้วัด

| ระยะ | งาน | ผ่านเมื่อ |
| --- | --- | --- |
| A | ปิดสิทธิ์ สร้างตาราง วัดโมเดลที่ 64K | บัญชี Agent เขียนไม่ได้ และความเร็วรับได้ |
| B | job 001 ด้วย harness | DONE จาก test ที่ harness รันเอง และทำต่อได้หลังปิดกลางงาน |
| C | job pack, dependency, lesson อัตโนมัติ | ดีกว่า Hermes ธรรมดา |
| D | Recall ผ่าน Qdrant แล้วจึง Neo4j | มีปัญหาจริงที่ keyword search แก้ไม่ได้ |
| E | พิจารณา LangGraph หรือหลาย Agent | โครงสร้างเดิมแก้ไม่ได้ |

ตัวชี้วัด: อัตราผ่าน Verify ครั้งแรก จำนวนครั้งที่ลองใหม่ จำนวนครั้งที่คนต้องช่วย เวลาต่องาน และความผิดพลาดซ้ำ

ก่อนใช้งานจริง ให้ pin เวอร์ชัน image แทน `latest` เพื่อให้ `tool_version` ของ lesson มีความหมาย

## 10. ทักษะของ Graph Harness Engineer

- ออกแบบ task graph, state machine และ data model
- เขียน harness: timeout, retry, resume และสิทธิ์
- ออกแบบการประเมินผลและ test
- ทำ tracing และวิเคราะห์สาเหตุที่งานล้ม
- ดูแลความรู้: แหล่งที่มา เวอร์ชัน และการยกเลิก lesson ที่ผิด
