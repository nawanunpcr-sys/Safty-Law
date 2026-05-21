import streamlit as st
import pandas as pd
from supabase import create_client, Client
import google.generativeai as genai
import json
from PIL import Image
import io

# ตั้งค่าหน้าตาของเว็บไซต์
st.set_page_config(page_title="ระบบทะเบียนกฎหมายความปลอดภัย", layout="wide", page_icon="⚖️")

# --- 1. ส่วนเชื่อมต่อ API ---
st.sidebar.header("⚙️ ตั้งค่าการเชื่อมต่อระบบ")
SUPABASE_URL = st.sidebar.text_input("Supabase URL", "https://sjgjkmnijxgphqukfzek.supabase.co/rest/v1/")
SUPABASE_KEY = st.sidebar.text_input("Supabase Anon Key", type="password")
GEMINI_KEY = st.sidebar.text_input("Gemini API Key", type="password")

if not SUPABASE_KEY or not GEMINI_KEY:
    st.warning("⚠️ กรุณากรอก Supabase Key และ Gemini API Key ที่แถบซ้ายมือก่อนเริ่มต้นใช้งานครับ")
    st.stop()

# ประกาศตัวแปร Client
supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)
genai.configure(api_key=GEMINI_KEY)

# --- 2. ฟังก์ชันเสริมสำหรับดึงข้อมูล ---
def get_departments():
    res = supabase.table("departments").select("*").execute()
    return pd.DataFrame(res.data)

def get_tasks_with_dept():
    res = supabase.table("compliance_tasks").select("*, departments(name), laws(title)").execute()
    if not res.data:
        return pd.DataFrame()
    
    flat_data = []
    for row in res.data:
        flat_data.append({
            "ID งาน": row["id"],
            "ชื่อกฎหมาย": row["laws"]["title"] if row.get("laws") else "ไม่ระบุ",
            "แผนกที่รับผิดชอบ": row["departments"]["name"] if row.get("departments") else "ไม่ระบุ",
            "ใครต้องทำ": row["who_role"],
            "ต้องทำอะไร": row["what_to_do"],
            "พื้นที่/ที่ไหน": row["where_location"],
            "ทำอย่างไร": row["how_to_do"],
            "เอกสารที่เกี่ยวข้อง": row["required_docs"],
            "สถานะอนุมัติ (จป.)": row["is_approved"],
            "สถานะการดำเนินงาน": row["status"],
            "department_id": row["department_id"]
        })
    return pd.DataFrame(flat_data)

# --- 3. ส่วนหน้าจอหลัก (Menu Navigation) ---
st.title("⚖️ ระบบทะเบียนกฎหมาย & สแกนวิเคราะห์ข้อบังคับด้วย AI")
menu = ["📊 แดชบอร์ดภาพรวม", "📸 อัปโหลดสแกน & AI วิเคราะห์", "✅ จป. ตรวจสอบและอนุมัติ", "🏢 งานสำหรับแต่ละแผนก", "⚙️ จัดการข้อมูล (Excel Style)"]
choice = st.sidebar.selectbox("เมนูใช้งาน", menu)

df_tasks = get_tasks_with_dept()
df_depts = get_departments()

# ---------------------------------------------------------
# MENU 1: DASHBOARD (คงเดิม)
# ---------------------------------------------------------
if choice == "📊 แดชบอร์ดภาพรวม":
    st.subheader("📊 ผลการประเมินและการปฏิบัติตามกฎหมายองค์กร")
    if df_tasks.empty:
        st.info("ยังไม่มีข้อมูลในระบบ กรุณาไปที่เมนูสแกนเพื่อเพิ่มกฎหมายครับ")
    else:
        approved_tasks = df_tasks[df_tasks["สถานะอนุมัติ (จป.)"] == True]
        if approved_tasks.empty:
            st.warning("มีงานในระบบ แต่ยังไม่มีงานใดถูกกด 'อนุมัติ (Approve)' โดย จป.")
        else:
            total_app = len(approved_tasks)
            completed_app = len(approved_tasks[approved_tasks["สถานะการดำเนินงาน"] == "เสร็จสิ้น"])
            rate = (completed_app / total_app) * 100
            
            col1, col2, col3 = st.columns(3)
            col1.metric("จำนวนข้อบังคับกฎหมายทั้งหมด", f"{total_app} ข้อ")
            col2.metric("ดำเนินการเสร็จสิ้นแล้ว", f"{completed_app} ข้อ")
            col3.metric("เปอร์เซ็นต์ความปลอดภัยองค์กร", f"{rate:.2f}%")
            st.progress(int(rate))
            st.markdown("---")
            
            st.subheader("🏢 สถานะความคืบหน้าแยกตามแผนก")
            dept_stats = []
            for _, d in df_depts.iterrows():
                d_tasks = approved_tasks[approved_tasks["แผนกที่รับผิดชอบ"] == d["name"]]
                t_count = len(d_tasks)
                c_count = len(d_tasks[d_tasks["สถานะการดำเนินงาน"] == "เสร็จสิ้น"])
                p_count = len(d_tasks[d_tasks["สถานะการดำเนินงาน"] == "รอดำเนินการ"])
                dept_stats.append({
                    "แผนก": d["name"], "งานทั้งหมดที่ได้รับ": t_count, "เสร็จสิ้นแล้ว": c_count, "รอดำเนินการ": p_count,
                    "ความคืบหน้า (%)": (c_count / t_count * 100) if t_count > 0 else 100.0
                })
            df_dept_summary = pd.DataFrame(dept_stats)
            st.dataframe(df_dept_summary, use_container_width=True)
            st.bar_chart(df_dept_summary.set_index("แผนก")[["เสร็จสิ้นแล้ว", "รอดำเนินการ"]])

# ---------------------------------------------------------
# MENU 2: UPLOAD SCAN & AI ANALYZE (อัปเกรดใหม่รองรับการสแกน)
# ---------------------------------------------------------
elif choice == "📸 อัปโหลดสแกน & AI วิเคราะห์":
    st.subheader("📸 อัปโหลดประกาศราชกิจจานุเบกษา (ไฟล์ PDF หรือ รูปภาพ) เพื่อให้ AI สแกนและตีความ")
    
    # ช่องกรอกข้อมูลเบื้องต้น
    law_title_input = st.text_input("ชื่อประกาศ/กฎหมายฉบับนี้ (เช่น ประกาศกระทรวงเรื่องหม้อน้ำ 2567):", "")
    law_type = st.selectbox("ประเภทกฎหมาย:", ["พระราชบัญญัติ (พ.ร.บ.)", "กฎกระทรวง", "ประกาศกระทรวง", "ระเบียบ/ข้อบังคับอื่นๆ"])
    
    # 📑 กล่องอัปโหลดไฟล์ รองรับทั้ง PDF และรูปภาพถ่ายประกาศ
    uploaded_file = st.file_uploader("เลือกไฟล์ประกาศกฎหมายของคุณ (รองรับ PDF, PNG, JPG):", type=["pdf", "png", "jpg", "jpeg"])
    
    if st.button("🚀 เริ่มสแกนอ่านและวิเคราะห์ด้วย AI"):
        if uploaded_file and law_title_input:
            with st.spinner("🕵️ AI กำลังอ่านและแกะข้อความจากไฟล์ประกาศ พร้อมตีความโครงสร้าง 5W1H..."):
                try:
                    # เตรียมข้อมูลส่งให้ Gemini ตามประเภทไฟล์
                    file_bytes = uploaded_file.read()
                    
                    if uploaded_file.type == "application/pdf":
                        # ถ้าเป็น PDF ส่งเป็นข้อมูล Raw bytes ของเอกสารได้เลย
                        contents_data = [{
                            "mime_type": "application/pdf",
                            "data": file_bytes
                        }]
                    else:
                        # ถ้าเป็นรูปภาพเปิดผ่าน PIL Image
                        image = Image.open(io.BytesIO(file_bytes))
                        contents_data = [image]
                    
                    # ร่างคำสั่ง Prompt ให้ AI ทำตัวเป็นผู้เชี่ยวชาญด้านกฎหมายโรงงาน
                    prompt = f"""
                    คุณคือ จป. วิชาชีพ และผู้เชี่ยวชาญกฎหมายความปลอดภัยในโรงงาน
                    จงอ่านและสแกนข้อความจากไฟล์ประกาศกฎหมายที่แนบมานี้ จากนั้นวิเคราะห์แยกแยะข้อบังคับออกมาเป็นงานย่อยๆ ให้แต่ละแผนกที่เกี่ยวข้อง
                    โดยตอบกลับเป็นรูปแบบ JSON Object เท่านั้น ห้ามมีคำอธิบายอื่นนอกเหนือจากโครงสร้าง JSON
                    
                    รูปแบบ JSON ที่ต้องการ:
                    {{
                        "raw_text_extracted": "สรุปเนื้อหาสำคัญที่แกะออกมาจากไฟล์ประกาศ",
                        "tasks": [
                            {{
                                "department": "ชื่อแผนก (เลือกให้ตรงเป๊ะๆ กับสี่ชื่อนี้เท่านั้น: ฝ่ายผลิต, ฝ่ายซ่อมบำรุง, ฝ่าย HR & จป., ฝ่ายคลังสินค้า)",
                                "who_role": "ใคร/ตำแหน่งไหนต้องทำ",
                                "what_to_do": "ต้องทำอะไร",
                                "where_location": "ทำที่ไหน/พื้นที่ไหน",
                                "how_to_do": "ทำอย่างไร (ขั้นตอนปฏิบัติแบบย่อ)",
                                "required_docs": "เอกสารหลักฐานกฎหมายที่ต้องจัดทำหรือจัดเก็บ"
                            }}
                        ]
                    }}
                    """
                    contents_data.append(prompt)
                    
                    # เรียกใช้โมเดล Gemini มัลติโมเดลเพื่ออ่านไฟล์
                    model = genai.GenerativeModel('gemini-1.5-flash')
                    response = model.generate_content(
                        contents_data,
                        generation_config={"response_mime_type": "application/json"}
                    )
                    
                    # แปลงผลลัพธ์ JSON จาก AI
                    result_json = json.loads(response.text)
                    extracted_text = result_json.get("raw_text_extracted", "สแกนเนื้อหาจากไฟล์")
                    ai_tasks = result_json.get("tasks", [])
                    
                    # 1. บันทึกข้อมูลกฎหมายหลักลงฐานข้อมูล Supabase
                    law_ins = supabase.table("laws").insert({
                        "title": law_title_input,
                        "law_type": law_type,
                        "source_url": "อัปโหลดโดยผู้ใช้ผ่านระบบสแกน",
                        "raw_text": extracted_text,
                        "ai_analyzed": True
                    }).execute()
                    
                    law_id = law_ins.data[0]["id"]
                    
                    # 2. บันทึกงานแยกตามแผนก โดยตั้งค่ารอ จป. ตรวจสอบ (is_approved = False)
                    for t in ai_tasks:
                        match_dept = df_depts[df_depts["name"] == t["department"]]
                        dept_id = int(match_dept.iloc[0]["id"]) if not match_dept.empty else 3
                        
                        supabase.table("compliance_tasks").insert({
                            "law_id": law_id,
                            "department_id": dept_id,
                            "who_role": t["who_role"],
                            "what_to_do": t["what_to_do"],
                            "where_location": t["where_location"],
                            "how_to_do": t["how_to_do"],
                            "required_docs": t["required_docs"],
                            "is_approved": False
                        }).execute()
                    
                    st.success(f"🎉 สแกนและวิเคราะห์กฎหมาย '{law_title_input}' สำเร็จ! งานย่อยถูกส่งไปที่เมนูอนุมัติเรียบร้อย")
                except Exception as e:
                    st.error(f"เกิดข้อผิดพลาดในการประมวลผล: {str(e)}")
        else:
            st.error("กรุณากรอกชื่อกฎหมายและอัปโหลดไฟล์ให้ครบถ้วนก่อนกดปุ่มครับ")

# ---------------------------------------------------------
# MENU 3: APPROVE WORKFLOW (คงเดิม)
# ---------------------------------------------------------
elif choice == "✅ จป. ตรวจสอบและอนุมัติ":
    st.subheader("🔒 ศูนย์อนุมัติข้อบังคับกฎหมายโดย จป. วิชาชีพ")
    if df_tasks.empty:
        st.info("ไม่มีงานค้างอนุมัติในระบบ")
    else:
        pending_tasks = df_tasks[df_tasks["สถานะอนุมัติ (จป.)"] == False]
        if pending_tasks.empty:
            st.success("✨ ยอดเยี่ยมมากครับ! ไม่มีงานกฎหมายค้างอนุมัติในขณะนี้")
        else:
            for idx, row in pending_tasks.iterrows():
                with st.expander(f"📋 งานของ [{row['แผนกที่รับผิดชอบ']}] - เรื่อง: {row['ชื่อกฎหมาย']}"):
                    st.markdown(f"**👤 ใครต้องทำ:** {row['ใครต้องทำ']}")
                    st.markdown(f"**🎯 ต้องทำอะไร:** {row['ต้องทำอะไร']}")
                    st.markdown(f"**📍 พื้นที่ปฏิบัติงาน:** {row['พื้นที่/ที่ไหน']}")
                    st.markdown(f"**🛠️ วิธีการดำเนินงานตามกฎหมาย:** {row['ทำอย่างไร']}")
                    st.markdown(f"**📄 เอกสารหลักฐานที่ต้องเก็บ:** {row['เอกสารที่เกี่ยวข้อง']}")
                    if st.button(f"👍 อนุมัติส่งมอบงานนี้ให้ [{row['แผนกที่รับผิดชอบ']}]", key=f"app_{row['ID งาน']}"):
                        supabase.table("compliance_tasks").update({"is_approved": True}).eq("id", row["ID งาน"]).execute()
                        st.success("อนุมัติสำเร็จ!")
                        st.rerun()

# ---------------------------------------------------------
# MENU 4: DEPARTMENT VIEW (คงเดิม)
# ---------------------------------------------------------
elif choice == "🏢 งานสำหรับแต่ละแผนก":
    st.subheader("🏢 พื้นที่ติดตามงานของหัวหน้าแผนกและผู้รับผิดชอบ")
    selected_dept = st.selectbox("เลือกแผนกของคุณเพื่อเข้าตรวจเช็กงาน:", df_depts["name"].tolist())
    if df_tasks.empty:
        st.info("ไม่มีงานในระบบ")
    else:
        dept_approved_tasks = df_tasks[(df_tasks["แผนกที่รับผิดชอบ"] == selected_dept) & (df_tasks["สถานะอนุมัติ (จป.)"] == True)]
        if dept_approved_tasks.empty:
            st.info(f"ขณะนี้แผนก {selected_dept} ยังไม่มีงานกฎหมายที่ต้องปฏิบัติครับ")
        else:
            for idx, row in dept_approved_tasks.iterrows():
                with st.container(border=True):
                    st.markdown(f"### 🎯 ภารกิจ: {row['ต้องทำอะไร']}")
                    st.caption(f"อ้างอิงจาก: {row['ชื่อกฎหมาย']}")
                    c1, c2, c3 = st.columns(3)
                    c1.markdown(f"**👤 ผู้รับผิดชอบหลัก:** {row['ใครต้องทำ']}")
                    c2.markdown(f"**📍 สถานที่:** {row['พื้นที่/ที่ไหน']}")
                    c3.markdown(f"**📄 เอกสารส่งตรวจ:** {row['เอกสารที่เกี่ยวข้อง']}")
                    st.markdown(f"**🛠️ ขั้นตอนวิธีทำ:** {row['ทำอย่างไร']}")
                    
                    current_status = row["สถานะการดำเนินงาน"]
                    status_options = ["รอดำเนินการ", "กำลังทำ", "เสร็จสิ้น"]
                    idx_status = status_options.index(current_status) if current_status in status_options else 0
                    new_status = st.selectbox(f"อัปเดตความคืบหน้า:", status_options, index=idx_status, key=f"status_{row['ID งาน']}")
                    if new_status != current_status:
                        supabase.table("compliance_tasks").update({"status": new_status}).eq("id", row["ID งาน"]).execute()
                        st.success("บันทึกสถานะใหม่เรียบร้อย!")
                        st.rerun()

# ---------------------------------------------------------
# MENU 5: EXCEL-LIKE DATA EDITOR (คงเดิม - แก้ไขได้อิสระ)
# ---------------------------------------------------------
elif choice == "⚙️ จัดการข้อมูล (Excel Style)":
    st.subheader("⚙️ ตารางแก้ไขทะเบียนกฎหมายแบบตามใจชอบ (สไตล์ Excel / Google Sheets)")
    res_raw = supabase.table("compliance_tasks").select("*").execute()
    if not res_raw.data:
        st.info("ยังไม่มีข้อมูลข้อบังคับย่อยในระบบ")
    else:
        df_raw = pd.DataFrame(res_raw.data)
        cols_order = ["id", "law_id", "department_id", "who_role", "what_to_do", "where_location", "how_to_do", "required_docs", "is_approved", "status"]
        df_raw = df_raw[cols_order]
        
        edited_df = st.data_editor(df_raw, num_rows="dynamic", use_container_width=True, key="excel_editor")
        if st.button("💾 บันทึกการแก้ไขข้อมูลทั้งหมดลงฐานข้อมูล"):
            with st.spinner("กำลังบันทึกข้อมูล..."):
                for _, row in edited_df.iterrows():
                    row_dict = row.to_dict()
                    task_id = row_dict["id"]
                    del row_dict["id"]
                    supabase.table("compliance_tasks").update(row_dict).eq("id", task_id).execute()
                st.success("บันทึกการเปลี่ยนแปลงทั้งหมดเข้าตารางข้อมูลสำเร็จแล้วครับ! 🎉")
                st.rerun()
