# GHE: Graph Harness Engineering สำหรับ AI Agent

ฉบับแก้ไขและเรียบเรียงใหม่ · 29 ธันวาคม 2026

## 1. สรุป

งาน GHE คือการออกแบบ **กราฟ** (งานอะไร ต้องทำก่อนหลังอย่างไร ความรู้ใดเกี่ยวข้อง) และ **harness** (สิ่งแวดล้อมที่ควบคุมให้ Agent ทำงานตามกราฟได้อย่างปลอดภัย ตรวจสอบได้ และเรียนรู้จากงานเดิม)

คำว่า “Graph Harness Engineering” ในเอกสารนี้เป็นชื่อที่ใช้รวมสองแนวคิด ไม่ใช่มาตรฐานอุตสาหกรรม งานสำรวจล่าสุดแยก Harness Engineering (ขยายความสามารถของ Agent แต่ละตัว) ออกจาก Graph Engineering (จัดระเบียบงาน การประสานงาน และสถานะระดับระบบ) [\[1\]](https://arxiv.org/pdf/2608.21156)

ข้อเสนอหลัก: เริ่มด้วย Agent ตัวเดียว (Hermes) ใช้ Postgres เป็นข้อมูลหลัก ใช้ Neo4j เป็นแผนที่ความสัมพันธ์ และยังไม่ต้องเพิ่ม LangGraph

## 2. แนวคิดหลัก

| ชั้น | คำถามที่ตอบ | ตัวอย่าง |
| --- | --- | --- |
| Model | คิดและสร้างข้อความอย่างไร | qwen3.5-4b บน llama-server |
| Harness | ใช้เครื่องมืออะไรได้ จำอะไร หยุดเมื่อไร | สิทธิ์ เครื่องมือ memory log การตรวจผล |
| Loop | ลองแล้วตรวจและแก้อย่างไร | Build → Verify → ลองใหม่ |
| Graph | งานใดขึ้นกับงานใด ความรู้ใดเชื่อมกัน | dependency ของ Task และความสัมพันธ์ของ Skill, Lesson |

งานที่ยาวกว่าหนึ่ง context window ต้องมีสิ่งส่งต่อที่ชัดเจน เพราะ session ใหม่จำงานก่อนหน้าไม่ได้ [\[2\]](https://anthropic.com/engineering/effective-harnesses-for-long-running-agents) การแตกงานเป็นชิ้นเล็กและส่งต่อด้วยไฟล์หรือข้อมูลที่มีโครงสร้างจึงสำคัญ [\[3\]](https://www.anthropic.com/engineering/harness-design-long-running-apps?text=1)

## 3. LangGraph กับ Neo4j (ฉบับแก้ไข)

สองตัวนี้ไม่ใช่ของประเภทเดียวกัน LangGraph เป็นตัวรัน workflow ส่วน Neo4j เป็นฐานข้อมูลกราฟ

| มิติ | LangGraph | Neo4j |
| --- | --- | --- |
| บทบาท | รัน node และเลือกเส้นทาง | เก็บ node และความสัมพันธ์ |
| ความยืดหยุ่น | ชนิด node กำหนดในโค้ด แต่แตกงานตอนรันได้ (เช่น `Send`) และเก็บแผนเป็นข้อมูลใน state ได้ [\[4\]](https://docs.langchain.com/oss/langgraph/graph-api) | แก้แผนเป็นข้อมูลได้ แต่ harness ต้องมีโค้ดรองรับชนิดงานนั้น |
| Tracing | checkpointer บันทึก state และย้อนดูได้ [\[5\]](https://docs.langchain.com/oss/python/langgraph/persistence) ข้อมูลจะหายถ้าใช้แบบ in-memory | เก็บ TraceStep และค้นความสัมพันธ์ข้ามงานได้ ถ้าเราออกแบบและบันทึกเอง |
| คนอนุมัติ | มี interrupt โดยต้องมี checkpointer และงานจริงควรใช้แบบถาวร [\[6\]](https://docs.langchain.com/oss/python/langgraph/interrupts) | ต้องทำใน harness เช่น สถานะ WAITING\_APPROVAL |
| กันวนลูป | มี recursion limit [\[7\]](https://docs.langchain.com/oss/javascript/langgraph/errors/GRAPH_RECURSION_LIMIT.md) แต่สิทธิ์เครื่องมือยังต้องคุมเอง | harness ต้องคุมทั้งหมด |
| ความเร็ว | overhead ต่ำ (ถาวรแล้วมีการเขียนฐานข้อมูล) | มีการเรียกฐานข้อมูล ซึ่งมักเล็กมากเมื่อเทียบกับเวลาที่ LLM ช้าใช้ |

การใช้สองตัวร่วมกันเป็นทางเลือกหนึ่ง ไม่ใช่ best practice ตายตัว ถ้ามี Hermes เป็น loop อยู่แล้ว การเพิ่ม LangGraph จะทำให้มีตัวควบคุมงานสองชั้น ควรเพิ่มเมื่อต้องการบังคับลำดับขั้นหรือจุดอนุมัติที่ Hermes ทำได้ไม่พอ

Neo4j Community Edition เหมาะกับเครื่องเดียว ส่วน clustering และ online backup อยู่ใน Enterprise [\[8\]](https://neo4j.com/docs/operations-manual/current/introduction/index.html) จึงต้องวางแผนสำรองข้อมูลแบบ offline เอง

## 4. สถาปัตยกรรมที่แนะนำ

| ส่วน | หน้าที่ | เป็นเจ้าของข้อมูล |
| --- | --- | --- |
| Open WebUI | หน้าจอสั่งงาน เชื่อม Hermes ผ่าน API [\[9\]](https://docs.openwebui.com/getting-started/quick-start/connect-an-agent/hermes-agent/) | ประวัติแชต |
| Hermes | วางแผนย่อยและเรียกเครื่องมือ | session ของ agent |
| Harness (Python) | เลือกงาน ส่งให้ Hermes ตรวจผล บังคับกติกา | ไม่เก็บสถานะในตัว |
| Neo4j | สำเนาความสัมพันธ์สำหรับสืบค้น | ไม่เป็นเจ้าของ สร้างใหม่จาก Postgres ได้ |
| Postgres (appdb) | task, lesson, หลักฐาน และ trace แบบเพิ่มอย่างเดียว | ข้อมูลหลักทั้งหมด |
| Qdrant | ค้น Lesson ที่ความหมายใกล้กัน | ดัชนีเวกเตอร์ สร้างใหม่ได้ |
| SearXNG, Firecrawl | ค้นและอ่านแหล่งข้อมูล | ไม่มี |

กติกาสำคัญ: ใช้ `id` เดียวกันทั้งสามฐานข้อมูล และข้อมูลแต่ละอย่างมีเจ้าของที่เดียว

## 5. Graph data model

Node: `Goal`, `Task`, `Skill`, `Run`, `Lesson`, `Source`

ความสัมพันธ์:

- `(Task)-[:PART_OF]->(Goal)` และ `(Task)-[:DEPENDS_ON]->(Task)`
- `(Task)-[:USES]->(Skill)`
- `(Run)-[:ATTEMPT_OF]->(Task)`
- `(Lesson)-[:LEARNED_FROM]->(Run)`, `(Lesson)-[:APPLIES_TO]->(Skill)`, `(Lesson)-[:CITES]->(Source)`

สถานะ Task: `PENDING → RUNNING → VERIFYING → DONE` และทางแยก `WAITING_APPROVAL`, `FAILED`, `ESCALATED`

```sql
CREATE TABLE task (
  id        text PRIMARY KEY,
  job_id    text NOT NULL,
  status    text NOT NULL DEFAULT 'PENDING',
  priority  int  NOT NULL DEFAULT 0,
  attempt   int  NOT NULL DEFAULT 0,
  heartbeat timestamptz
);
CREATE TABLE task_dep (
  task_id    text REFERENCES task,
  depends_on text REFERENCES task,
  PRIMARY KEY (task_id, depends_on)
);

-- เพิ่ม dependency โดยไม่ให้เกิดวงวน ($1 ต้องรอ $2)
WITH RECURSIVE r(id) AS (
  SELECT $2::text
  UNION
  SELECT d.depends_on FROM task_dep d JOIN r ON d.task_id = r.id
)
INSERT INTO task_dep SELECT $1, $2
WHERE NOT EXISTS (SELECT 1 FROM r WHERE id = $1);

-- หยิบงานที่พร้อมทำ
UPDATE task SET status = 'RUNNING', heartbeat = now(),
                attempt = attempt + 1
WHERE id = (
  SELECT t.id FROM task t
  WHERE t.status = 'PENDING' AND NOT EXISTS (
    SELECT 1 FROM task_dep d JOIN task p ON p.id = d.depends_on
    WHERE d.task_id = t.id AND p.status <> 'DONE')
  ORDER BY t.priority DESC LIMIT 1
  FOR UPDATE SKIP LOCKED)
RETURNING *;

-- กู้งานที่ค้าง
UPDATE task SET status = CASE WHEN attempt >= 2
                         THEN 'ESCALATED' ELSE 'PENDING' END
WHERE status = 'RUNNING'
  AND heartbeat < now() - interval '15 minutes';
```

ค่า 15 นาทีและ 2 ครั้งเป็นค่าเริ่มต้นที่เสนอ ควรปรับตามเวลาจริงของเครื่อง

## 6. วงจรการทำงาน

**Spec → Research → Plan → \[Build → Verify\] → Review → Learn** โดยมี Guard คุมทุกขั้น

| ขั้น | ผลลัพธ์ที่ต้องได้ |
| --- | --- |
| Spec | เป้าหมาย ขอบเขต และเกณฑ์ผ่านที่ตรวจได้ |
| Research | ค้น Lesson เดิมก่อน แล้วจึงค้นภายนอก พร้อมบันทึกแหล่งที่มา |
| Plan | Task และ dependency ใน Postgres |
| Build | ผลงานและ log |
| Verify | ผลทดสอบจริง ไม่ใช่คำยืนยันของ Agent |
| Review | ผ่าน ส่งกลับแก้ หรือส่งให้คน |
| Learn | บันทึก Lesson เฉพาะที่ผ่านการตรวจ |

## 7. กติกาของ Harness

- จำกัดจำนวนขั้น เวลา และจำนวนครั้งที่ลองใหม่ต่อ Task
- ตรวจจับการทำซ้ำ: เรียกเครื่องมือเดิมด้วยข้อมูลเดิม หรือได้ error เดิมหลายครั้ง ให้หยุดและส่งต่อคน
- ให้สิทธิ์เท่าที่จำเป็น โดยตั้ง MCP ของ Neo4j เป็น read-only ด้วย `NEO4J_READ_ONLY=true` สำหรับ Agent [\[10\]](https://github.com/neo4j-contrib/mcp-neo4j/blob/main/servers/mcp-neo4j-cypher/README.md) และให้ harness เป็นผู้เขียนสถานะ
- ใช้สิทธิ์จำกัดกับ Postgres ด้วย เพราะ Agent ไม่ควรแก้หรือลบ trace ของตัวเอง
- ขออนุมัติก่อนลบข้อมูล ส่งข้อมูลออกภายนอก หรือรันคำสั่งที่ย้อนกลับไม่ได้
- ถือว่าเนื้อหาจากเว็บเป็นข้อมูล ไม่ใช่คำสั่ง เพื่อลดความเสี่ยง prompt injection
- ก่อนลองใหม่ ตรวจว่าการกระทำรอบก่อนสำเร็จไปแล้วหรือไม่

## 8. ข้อจำกัดของโมเดลเล็กและ GPU 4 GB

- ส่งให้โมเดลครั้งละ Task เดียว พร้อม Lesson ที่เกี่ยวข้องไม่เกินสองสามข้อ
- เปิดเฉพาะเครื่องมือที่ขั้นนั้นต้องใช้ เพื่อประหยัด context
- ให้โค้ดทำงานที่ตายตัว เช่น เลือกงาน เปลี่ยนสถานะ และบันทึก trace ไม่ต้องให้ LLM คิด
- ถ้า Lesson เป็นภาษาไทย ควรทดสอบ embedding แบบ multilingual เพราะ all-MiniLM-L6-v2 เน้นภาษาอังกฤษ

## 9. แผนลงมือทำ

| ระยะ | งาน | ผ่านเมื่อ |
| --- | --- | --- |
| 1 | ตาราง task, lesson และ trace ใน Postgres | สร้างงานสามขั้นและหยิบได้ถูกลำดับ |
| 2 | Harness เรียก Hermes ทีละ Task | ปิดโปรแกรมกลางงานแล้วทำต่อได้ |
| 3 | Guard และ Verify | งานที่วนหรือค้างถูกหยุดและแจ้งคน |
| 4 | Learn และ Recall ผ่าน Qdrant | งานคล้ายเดิมดึง Lesson ที่ถูกต้องมาใช้ |
| 5 | พิจารณา LangGraph หรือหลาย Agent | มีปัญหาจริงที่โครงสร้างเดิมแก้ไม่ได้ |

ตัวชี้วัด: อัตราผ่าน Verify ครั้งแรก จำนวนครั้งที่ลองใหม่ต่องาน จำนวนครั้งที่ต้องให้คนช่วย เวลาต่องาน และสัดส่วนงานที่ใช้ Lesson แล้วผ่าน

## 10. ทักษะของ Graph Harness Engineer

- ออกแบบ task graph, state machine และ data model
- เขียน harness: tool interface, timeout, retry, resume และสิทธิ์
- ออกแบบการประเมินผลและการทดสอบ
- ทำ tracing และวิเคราะห์สาเหตุที่งานล้ม
- จัดการความรู้: แหล่งที่มา เวอร์ชัน และการยกเลิก Lesson ที่ผิด

## 11. ผลตรวจ ProofLoop (white paper v0.2)

แก่นของ ProofLoop ใช้ได้: ไม่มีหลักฐาน ก็ไม่เป็น lesson แต่มีบางจุดต้องแก้ก่อนสร้าง และยังไม่มีการทดลองยืนยันว่าได้ผลกับโมเดล 4B

| จุดที่พบ | ปัญหา | วิธีแก้ |
| --- | --- | --- |
| Route มาก่อน Recall | การเลือก `quick_fix` ต้องรู้ก่อนว่ามี lesson ที่พิสูจน์แล้ว | เรียงเป็น Frame → Recall → Route ทุก pack เริ่มด้วย `[1, 3, 2]` |
| ขั้น T ให้ test ใหม่ต้องไม่ผ่านก่อนแก้ | ใช้กับ `refactor` ไม่ได้ เพราะพฤติกรรมต้องเหมือนเดิม | bug และ feature: ไม่ผ่านก่อน ผ่านหลัง ส่วน refactor: ผ่านทั้งก่อนและหลัง |
| `proven` คือรันตรวจซ้ำแล้วผ่าน | พิสูจน์ว่าผลงานผ่าน แต่ไม่พิสูจน์ว่าสาเหตุใน lesson ถูก | ถอนวิธีแก้แล้ว test ต้องกลับมาไม่ผ่าน และเก็บ cause เป็นสมมติฐานจนกว่าจะใช้ซ้ำได้ |
| ใช้ซ้ำไม่ผ่านครั้งเดียวเป็น `stale` (หัวข้อ 6 ของ paper) | ขัดกับหัวข้อ 7 ที่ให้ตรวจก่อนว่า lesson ผิดจริง | เพิ่มสถานะ `suspect` ก่อนตัดสินเป็น `stale` หรือคืนสถานะเดิม |
| Agent รันใน container | ไม่ได้ระบุว่า Agent แก้ไฟล์ test ได้หรือไม่ | mount test และ controller แบบ read-only ตอน Build |
| Hermes มี memory และ skill ของตัวเอง | ความรู้ที่ยังไม่พิสูจน์อาจเลี่ยงด่านตรวจ | ปิดการเขียนอัตโนมัติ หรือนับเป็น `observation` |
| ประเมินด้วย 10 task ชุดเดียว | ตัวอย่างน้อย และแยกการเรียนรู้กับการจำคำตอบไม่ได้ | ให้เรียนจากชุดหนึ่ง วัดกับชุดใหม่ที่คล้ายกัน และรันซ้ำอย่างน้อย 3 รอบ |
| อ้าง AI-native SDLC ผ่าน Stride | มีต้นฉบับของ Anthropic | อ้างต้นฉบับโดยตรง [\[11\]](https://claude.com/blog/the-ai-native-sdlc-playbook) |

อ้างอิงอื่นใน paper ไม่ได้ตรวจซ้ำกับต้นฉบับในรอบนี้

## 12. นำ ProofLoop มาใช้ใน GHE

แบ่งหน้าที่ดังนี้: **GHE คือวิธีสร้างระบบ ส่วน ProofLoop คือกฎการเรียนรู้ที่ระบบนั้นบังคับใช้**

| ProofLoop | ส่วนใน GHE | ที่เก็บหรือผู้ทำ |
| --- | --- | --- |
| Controller | Harness (Python) | โค้ด ไม่ใช่ LLM |
| Job pack | แม่แบบ task graph | ไฟล์ YAML ที่ harness แปลงเป็น task และ dependency |
| Frame | Spec | `spec.md` |
| Recall | ค้น lesson | Qdrant หา แล้วตรวจสถานะใน Postgres |
| Route | เลือกแม่แบบกราฟ | กฎในโค้ด ถ้าไม่ชัดให้คนเลือก |
| Research, Plan, Build | Task ที่ส่งให้ Hermes | ทีละ Task |
| Verify | สถานะ VERIFYING | harness รัน test เอง |
| Review | WAITING\_APPROVAL เมื่อเสี่ยง | คนหรือโมเดลที่ใหญ่กว่า |
| Learn | เปลี่ยนสถานะ lesson | Postgres ก่อน แล้วจึงอัปเดต Qdrant และ Neo4j |
| Guard | กติกาในหัวข้อ 7 | harness และสิทธิ์ของระบบ |

การนำมาใช้ทำให้ต้องแก้ข้อเสนอ GHE เดิมหนึ่งข้อ: ข้อมูลหลักย้ายจาก Neo4j ไปอยู่ Postgres ตามหลัก "ข้อมูลหลักแหล่งเดียว" ของ ProofLoop หัวข้อ 4, 5, 6 และ 9 ปรับตามแล้ว

ขั้นแรกคือ job 001 (date parser) ด้วย `[1, 2, H, T, 6, 7]` โดยยังไม่ต้องใช้ Neo4j หรือ Qdrant

## อ้างอิง

ตรวจจากข้อความที่ค้นได้ ณ วันที่จัดทำ ไม่ได้อ่านครบทุกหน้า ส่วนสถาปัตยกรรม ตัวเลขค่าเริ่มต้น โค้ด SQL (ยังไม่ได้รัน) และแผนงาน เป็นข้อเสนอของผู้เรียบเรียง

1. [Graph Engineering in the Era of LLM Agents (arXiv 2608.21156)](https://arxiv.org/pdf/2608.21156)
2. [Anthropic: Effective harnesses for long-running agents](https://anthropic.com/engineering/effective-harnesses-for-long-running-agents)
3. [Anthropic: Harness design for long-running application development](https://www.anthropic.com/engineering/harness-design-long-running-apps?text=1)
4. [LangGraph: Graph API](https://docs.langchain.com/oss/langgraph/graph-api)
5. [LangGraph: Persistence](https://docs.langchain.com/oss/python/langgraph/persistence)
6. [LangGraph: Interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)
7. [LangGraph: GRAPH\_RECURSION\_LIMIT](https://docs.langchain.com/oss/javascript/langgraph/errors/GRAPH_RECURSION_LIMIT.md)
8. [Neo4j Operations Manual: Introduction](https://neo4j.com/docs/operations-manual/current/introduction/index.html)
9. [Open WebUI: Hermes Agent](https://docs.openwebui.com/getting-started/quick-start/connect-an-agent/hermes-agent/)
10. [Neo4j Cypher MCP server README](https://github.com/neo4j-contrib/mcp-neo4j/blob/main/servers/mcp-neo4j-cypher/README.md)
11. [Anthropic: The AI-Native SDLC playbook](https://claude.com/blog/the-ai-native-sdlc-playbook)
