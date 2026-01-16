import pdfplumber
import pandas as pd
import re
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.pagesizes import letter

# =========================
# CONFIGURATION
# =========================
PDF_PATH = r"C:\Users\DELL\Desktop\cleaned data\CRM_PDF_Accounts (1).pdf"
ACCOUNT_CSV = "Cleaned_Account_Data.csv"
CONTACT_CSV = "Cleaned_Contact_Data.csv"
OUTPUT_PDF = "Cleaned_Account_Contact.pdf"

# =========================
# HELPER: FORMAT REVENUE
# =========================
def format_revenue(rev_str):
    if not rev_str: return ""
    clean_str = rev_str.lower().strip()
    multiplier = 1
    if "million" in clean_str: multiplier = 1_000_000
    elif "billion" in clean_str: multiplier = 1_000_000_000
    nums = re.findall(r"[\d\.]+", clean_str.replace(",", ""))
    if not nums: return rev_str
    try:
        val_float = float(nums[0])
        final_val = val_float * multiplier
        return "${:,.0f}".format(final_val)
    except: return rev_str

# =========================
# 1. EXTRACT AND NORMALIZE TEXT
# =========================
print("Extracting text from PDF...")
full_text = ""
with pdfplumber.open(PDF_PATH) as pdf:
    for page in pdf.pages:
        txt = page.extract_text()
        if txt: full_text += txt + "\n"

# Remove all newlines to create a continuous stream of text
# This prevents newlines from breaking our regex patterns
full_text = re.sub(r"\n", " ", full_text)
full_text = re.sub(r"\s+", " ", full_text)

# =========================
# 2. PARSE DATA
# =========================
print("Parsing data...")
# Split into account blocks
blocks = re.split(r"The organization known as ", full_text)

accounts_list = []
contacts_list = []
pdf_data = [] 

for block in blocks:
    block = block.strip()
    if not block: continue
    
    # --- ACCOUNT INFO ---
    name_match = re.search(r"^(.*?) operates within", block)
    account_name = name_match.group(1).strip() if name_match else "Unknown"
    
    industry_match = re.search(r"within the (.*?) sector", block)
    industry = industry_match.group(1).strip() if industry_match else ""
    
    # Revenue: Look for "annual revenue of " and capture until a sentence finish
    # (Matches until a period followed by space and a Capital letter, or end of string)
    rev_match = re.search(r"annual revenue of (.*?)\.(?:\s+[A-Z]|$)", block)
    if not rev_match:
        # Fallback to simple period if the above fails
        rev_match = re.search(r"annual revenue of (.*?)\.", block)
    
    revenue = format_revenue(rev_match.group(1)) if rev_match else ""
    
    phone_match = re.search(r"contact number listed is (.*?),", block)
    acc_phone = phone_match.group(1).strip() if phone_match else ""
    
    site_match = re.search(r"website is mentioned as (.*?)\. Billing", block)
    website = site_match.group(1).strip() if site_match else ""

    addr_match = re.search(r"address as (.*?), located in (.*?), (.*?), postal code (.*?), (.*?)\. The associated", block)
    
    acc_obj = {
        "Name": account_name,
        "Industry": industry,
        "AnnualRevenue": revenue,
        "Phone": acc_phone,
        "Website": website,
        "BillingStreet": addr_match.group(1).strip() if addr_match else "",
        "BillingCity": addr_match.group(2).strip() if addr_match else "",
        "BillingState": addr_match.group(3).strip() if addr_match else "",
        "BillingPostalCode": addr_match.group(4).strip() if addr_match else "",
        "BillingCountry": addr_match.group(5).strip() if addr_match else ""
    }
    accounts_list.append(acc_obj)

    # --- CONTACT INFO ---
    account_contacts = []
    contact_section = re.search(r"associated contact information includes: (.*?)(?:All individuals|$)", block)
    
    if contact_section:
        c_text = contact_section.group(1).strip()
        raw_contacts = [c.strip() for c in c_text.split(";") if c.strip()]
        
        for rc in raw_contacts:
            c_name = ""; c_title = ""; c_email = ""; c_phone = ""
            
            nm = re.search(r"^(.*?), serving as", rc)
            if nm: c_name = nm.group(1).strip()
            
            tm = re.search(r"serving as (.*?), can be contacted at", rc)
            if tm: c_title = tm.group(1).strip()
                
            em = re.search(r"contacted at (.*?) or via phone", rc)
            if em: c_email = em.group(1).strip()
                
            pm = re.search(r"via phone (.*)$", rc)
            if pm: c_phone = pm.group(1).strip().rstrip(".")

            parts = c_name.split()
            fname = parts[0] if parts else ""
            lname = " ".join(parts[1:]) if len(parts) > 1 else ""
            
            c_obj = {
                "FirstName": fname, "LastName": lname, "Title": c_title,
                "Email": c_email, "Phone": c_phone, "AccountName": account_name
            }
            contacts_list.append(c_obj)
            account_contacts.append(c_obj)
                
    pdf_data.append({"account": acc_obj, "contacts": account_contacts})

# =========================
# 3. SAVE TO CSV
# =========================
if accounts_list: pd.DataFrame(accounts_list).to_csv(ACCOUNT_CSV, index=False)
if contacts_list: pd.DataFrame(contacts_list).to_csv(CONTACT_CSV, index=False)

# =========================
# 4. GENERATE PDF (REPORTLAB)
# =========================
print("Generating PDF Report...")
doc = SimpleDocTemplate(OUTPUT_PDF, pagesize=letter, rightMargin=30, leftMargin=30, topMargin=30, bottomMargin=30)
styles = getSampleStyleSheet()
elements = []
elements.append(Paragraph("CRM Data Extraction Report", styles["Heading1"]))
elements.append(Spacer(1, 20))

table_style = TableStyle([
    ('BACKGROUND', (0, 0), (-1, 0), colors.lightgrey),
    ('GRID', (0, 0), (-1, -1), 1, colors.black),
    ('LEFTPADDING', (0, 0), (-1, -1), 10),
    ('RIGHTPADDING', (0, 0), (-1, -1), 10),
])

for entry in pdf_data:
    acc = entry["account"]
    contacts = entry["contacts"]
    elements.append(Paragraph(f"<b>Account: {acc['Name']}</b>", styles["Heading3"]))
    acc_rows = [["Field", "Value"]] + [[k, str(v)] for k, v in acc.items()]
    t_acc = Table(acc_rows, colWidths=[150, 350])
    t_acc.setStyle(table_style)
    elements.append(t_acc)
    elements.append(Spacer(1, 15))
    
    if contacts:
        elements.append(Paragraph("Contacts", styles["Heading4"]))
        for c in contacts:
            c_rows = [["Field", "Value"]] + [[k, str(v)] for k, v in c.items() if k != "AccountName"]
            t_c = Table(c_rows, colWidths=[150, 350])
            t_c.setStyle(table_style)
            elements.append(t_c)
            elements.append(Spacer(1, 10))
    elements.append(Spacer(1, 20))

doc.build(elements)
print(f"✅ Final CSVs and PDF Generated successfully.")
