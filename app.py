import streamlit as st
import sqlite3
import pandas as pd
import hashlib
import hmac
import secrets
from datetime import date, datetime
from io import BytesIO

# ================== إعداد الصفحة ==================
st.set_page_config(
    page_title="حسابات محل الموبايل",
    page_icon="📱",
    layout="wide"
)

# تحسين اتجاه اللغة العربية (RTL)
st.markdown("""
    <style>
    html, body, [class*="css"] {
        direction: rtl;
        text-align: right;
    }
    div[data-testid="stMetricValue"] {
        direction: ltr;
        text-align: right;
    }
    </style>
""", unsafe_allow_html=True)

DB_PATH = "shop_accounts.db"

# ================== دوال التشفير ==================
def hash_password(password: str, salt: str = None) -> str:
    if salt is None:
        salt = secrets.token_hex(16)
    pwd_hash = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), 100000
    ).hex()
    return f"{salt}${pwd_hash}"

def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, pwd_hash = stored_hash.split("$")
        check = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt.encode("utf-8"), 100000
        ).hex()
        return hmac.compare_digest(check, pwd_hash)
    except Exception:
        return False

# ================== قاعدة البيانات ==================
def get_conn():
    return sqlite3.connect(DB_PATH, check_same_thread=False)

def init_db():
    conn = get_conn()
    cur = conn.cursor()

    # جدول إعدادات الأدمن (كلمة المرور)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    """)

    # جدول الحركات اليومية (إيراد / مصروف) للورديات
    cur.execute("""
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tx_date TEXT NOT NULL,
            shift TEXT NOT NULL,
            tx_type TEXT NOT NULL,
            category TEXT NOT NULL,
            description TEXT,
            amount REAL NOT NULL,
            payment_method TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)

    # إنشاء باسورد افتراضي لو أول تشغيل
    cur.execute("SELECT value FROM settings WHERE key = 'admin_password'")
    if cur.fetchone() is None:
        default_hash = hash_password("admin123")
        cur.execute("INSERT INTO settings (key, value) VALUES (?, ?)", ("admin_password", default_hash))

    conn.commit()
    conn.close()

def get_admin_hash() -> str:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT value FROM settings WHERE key = 'admin_password'")
    row = cur.fetchone()
    conn.close()
    return row[0] if row else ""

def update_admin_password(new_password: str):
    conn = get_conn()
    cur = conn.cursor()
    new_hash = hash_password(new_password)
    cur.execute("UPDATE settings SET value = ? WHERE key = 'admin_password'", (new_hash,))
    conn.commit()
    conn.close()

def add_transaction(tx_date, shift, tx_type, category, description, amount, payment_method):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO transactions (tx_date, shift, tx_type, category, description, amount, payment_method, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        str(tx_date), shift, tx_type, category, description,
        float(amount), payment_method, datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ))
    conn.commit()
    conn.close()

def delete_transaction(tx_id: int):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("DELETE FROM transactions WHERE id = ?", (int(tx_id),))
    conn.commit()
    conn.close()

def load_transactions() -> pd.DataFrame:
    conn = get_conn()
    df = pd.read_sql_query("SELECT * FROM transactions ORDER BY tx_date DESC, id DESC", conn)
    conn.close()
    return df

def to_excel_bytes(df: pd.DataFrame) -> bytes:
    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="الحركات اليومية")
    return output.getvalue()

init_db()

# ================== شاشة تسجيل الدخول ==================
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False

if not st.session_state.logged_in:
    st.title("📱 نظام حسابات محل الموبايل")
    st.subheader("تسجيل دخول الأدمن")

    with st.form("login_form"):
        pwd = st.text_input("كلمة مرور الأدمن", type="password")
        submitted = st.form_submit_button("دخول", use_container_width=True)
        if submitted:
            if verify_password(pwd, get_admin_hash()):
                st.session_state.logged_in = True
                st.rerun()
            else:
                st.error("كلمة المرور غير صحيحة!")
    st.info("كلمة المرور الافتراضية لأول تشغيل: `admin123` (يمكنك تغييرها بعد الدخول من قائمة الإعدادات).")
    st.stop()

# ================== القائمة الجانبية ==================
st.sidebar.title("📌 القائمة الرئيسية")
page = st.sidebar.radio(
    "اختر الصفحة:",
    ["تسجيل حركة (وردية)", "لوحة التحكم والتقارير", "سجل الحركات والحذف", "إعدادات الأدمن"]
)

st.sidebar.divider()
if st.sidebar.button("🚪 تسجيل الخروج", use_container_width=True):
    st.session_state.logged_in = False
    st.rerun()

# ================== القوائم الثابتة ==================
REV_CATEGORIES = [
    "مبيعات أجهزة جديدة",
    "مبيعات أجهزة مستعملة",
    "مبيعات إكسسوارات",
    "خدمات صيانة",
    "شحن رصيد وكروت",
    "إيرادات أخرى",
]
EXP_CATEGORIES = [
    "شراء بضاعة (أجهزة)",
    "شراء إكسسوارات",
    "قطع غيار صيانة",
    "إيجار المحل",
    "كهرباء ومياه وإنترنت",
    "رواتب وأجور",
    "نقل وشحن",
    "دعاية وتسويق",
    "مصروفات يومية / ضيافة",
    "مصروفات أخرى",
]
SHIFTS = ["وردية صباحية", "وردية مسائية"]
PAYMENT_METHODS = ["كاش", "فودافون كاش", "إنستاباي", "فيزا / ماستركارد", "تقسيط"]

# ================== 1. تسجيل حركة يومية ==================
if page == "تسجيل حركة (وردية)":
    st.title("📝 تسجيل إيراد / مصروف يومي")

    col_type, col_shift = st.columns(2)
    with col_type:
        tx_type = st.radio("نوع الحركة", ["إيراد", "مصروف"], horizontal=True)
    with col_shift:
        shift = st.selectbox("الوردية", SHIFTS)

    with st.form("tx_form", clear_on_submit=True):
        c1, c2, c3 = st.columns(3)
        with c1:
            tx_date = st.date_input("التاريخ", value=date.today())
        with c2:
            categories = REV_CATEGORIES if tx_type == "إيراد" else EXP_CATEGORIES
            category = st.selectbox("الفئة", categories)
        with c3:
            payment_method = st.selectbox("طريقة الدفع", PAYMENT_METHODS)

        c4, c5 = st.columns([1, 2])
        with c4:
            amount = st.number_input("المبلغ (ج.م)", min_value=0.0, step=10.0, format="%.2f")
        with c5:
            description = st.text_input("الوصف / البيان (مثال: بيع سامسونج A55 أو فاتورة كهرباء)")

        saved = st.form_submit_button("💾 حفظ الحركة", use_container_width=True)
        if saved:
            if amount <= 0:
                st.warning("من فضلك أدخل مبلغاً أكبر من صفر.")
            else:
                add_transaction(tx_date, shift, tx_type, category, description, amount, payment_method)
                st.success(f"تم تسجيل ({tx_type}) بمبلغ {amount:,.2f} ج.م بنجاح!")

    # ملخص سريع لليوم حسب الوردية
    st.divider()
    st.subheader(f"ملخص اليوم ({date.today()})")
    df = load_transactions()
    today_df = df[df["tx_date"] == str(date.today())] if not df.empty else pd.DataFrame()

    if today_df.empty:
        st.info("لا توجد حركات مسجلة اليوم حتى الآن.")
    else:
        for sh in SHIFTS:
            sh_df = today_df[today_df["shift"] == sh]
            rev = sh_df[sh_df["tx_type"] == "إيراد"]["amount"].sum()
            exp = sh_df[sh_df["tx_type"] == "مصروف"]["amount"].sum()
            net = rev - exp
            st.markdown(f"**{sh}:**")
            m1, m2, m3 = st.columns(3)
            m1.metric("الواردات", f"{rev:,.2f} ج.م")
            m2.metric("المصروفات", f"{exp:,.2f} ج.م")
            m3.metric("صافي الوردية", f"{net:,.2f} ج.م")

# ================== 2. لوحة التحكم والتقارير ==================
elif page == "لوحة التحكم والتقارير":
    st.title("📊 لوحة التحكم والتقارير")
    df = load_transactions()

    if df.empty:
        st.info("لا توجد بيانات بعد. ابدأ بتسجيل الحركات من صفحة (تسجيل حركة).")
    else:
        df["tx_date_dt"] = pd.to_datetime(df["tx_date"])

        f1, f2, f3 = st.columns(3)
        with f1:
            start_date = st.date_input("من تاريخ", value=df["tx_date_dt"].min().date())
        with f2:
            end_date = st.date_input("إلى تاريخ", value=df["tx_date_dt"].max().date())
        with f3:
            shift_filter = st.selectbox("تصفية حسب الوردية", ["الكل"] + SHIFTS)

        filtered = df[(df["tx_date_dt"].dt.date >= start_date) & (df["tx_date_dt"].dt.date <= end_date)]
        if shift_filter != "الكل":
            filtered = filtered[filtered["shift"] == shift_filter]

        total_rev = filtered[filtered["tx_type"] == "إيراد"]["amount"].sum()
        total_exp = filtered[filtered["tx_type"] == "مصروف"]["amount"].sum()
        net_profit = total_rev - total_exp
        margin = (net_profit / total_rev * 100) if total_rev > 0 else 0

        k1, k2, k3, k4 = st.columns(4)
        k1.metric("إجمالي الواردات", f"{total_rev:,.2f} ج.م")
        k2.metric("إجمالي المصروفات", f"{total_exp:,.2f} ج.م")
        k3.metric("صافي الربح", f"{net_profit:,.2f} ج.م")
        k4.metric("هامش الربح", f"{margin:.1f}%")

        st.divider()
        c_left, c_right = st.columns(2)
        with c_left:
            st.subheader("الواردات حسب الفئة")
            rev_cat = filtered[filtered["tx_type"] == "إيراد"].groupby("category")["amount"].sum()
            if not rev_cat.empty:
                st.bar_chart(rev_cat)
            else:
                st.caption("لا توجد واردات في هذه الفترة.")
        with c_right:
            st.subheader("المصروفات حسب الفئة")
            exp_cat = filtered[filtered["tx_type"] == "مصروف"].groupby("category")["amount"].sum()
            if not exp_cat.empty:
                st.bar_chart(exp_cat)
            else:
                st.caption("لا توجد مصروفات في هذه الفترة.")

        st.divider()
        st.subheader("ملخص طرق الدفع (كاش / فودافون كاش / إنستاباي...)")
        pay_summary = filtered.pivot_table(
            index="payment_method", columns="tx_type", values="amount", aggfunc="sum", fill_value=0
        )
        st.dataframe(pay_summary, use_container_width=True)

        # زر تصدير Excel
        excel_data = to_excel_bytes(filtered.drop(columns=["tx_date_dt"], errors="ignore"))
        st.download_button(
            label="📥 تحميل التقرير كملف Excel",
            data=excel_data,
            file_name=f"mobile_shop_report_{start_date}_to_{end_date}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )

# ================== 3. سجل الحركات والحذف ==================
elif page == "سجل الحركات والحذف":
    st.title("🗂️ سجل الحركات اليومية")
    df = load_transactions()

    if df.empty:
        st.info("لا توجد حركات مسجلة حالياً.")
    else:
        rename_map = {
            "id": "الرقم",
            "tx_date": "التاريخ",
            "shift": "الوردية",
            "tx_type": "النوع",
            "category": "الفئة",
            "description": "الوصف",
            "amount": "المبلغ",
            "payment_method": "طريقة الدفع",
            "created_at": "وقت التسجيل",
        }
        st.dataframe(df.rename(columns=rename_map), use_container_width=True, hide_index=True)

        st.divider()
        st.subheader("حذف حركة مسجلة بالخطأ")
        del_id = st.number_input("أدخل رقم الحركة (id) للحذف", min_value=1, step=1)
        if st.button("🗑️ حذف الحركة", type="primary"):
            if del_id in df["id"].values:
                delete_transaction(del_id)
                st.success(f"تم حذف الحركة رقم {del_id}.")
                st.rerun()
            else:
                st.error("رقم الحركة غير موجود.")

# ================== 4. إعدادات الأدمن (تغيير الباسورد) ==================
elif page == "إعدادات الأدمن":
    st.title("🔐 إعدادات الأدمن وتغيير كلمة المرور")

    with st.form("change_pwd_form"):
        old_pwd = st.text_input("كلمة المرور الحالية", type="password")
        new_pwd = st.text_input("كلمة المرور الجديدة", type="password")
        confirm_pwd = st.text_input("تأكيد كلمة المرور الجديدة", type="password")
        btn = st.form_submit_button("تحديث كلمة المرور", use_container_width=True)

        if btn:
            if not verify_password(old_pwd, get_admin_hash()):
                st.error("كلمة المرور الحالية غير صحيحة.")
            elif len(new_pwd) < 6:
                st.warning("يفضل أن تكون كلمة المرور الجديدة 6 أحرف أو أرقام على الأقل.")
            elif new_pwd != confirm_pwd:
                st.error("كلمة المرور الجديدة غير متطابقة مع التأكيد.")
            else:
                update_admin_password(new_pwd)
                st.success("تم تغيير كلمة المرور بنجاح! استخدمها في المرة القادمة عند تسجيل الدخول.")