# app.py

import streamlit as st
import google.generativeai as genai
import PyPDF2
import pandas as pd
import os
import re
from io import BytesIO

# --- 1. Streamlit App Configuration ---
# Streamlit page settings
st.set_page_config(
    page_title="Pakistan Criminal Law Chatbot",
    page_icon="⚖️",
    layout="wide",
)

st.title("⚖️ Pakistan Criminal Law Chatbot (Urdu/English)")
st.markdown("Aapka qanooni assistant jo Pakistan Penal Code (PPC) aur Criminal Procedure Code (CrPC) ke mutalliq sawaalon ke jawab deta hai.")

# --- 2. API Key Configuration ---
# API key ko .streamlit/secrets.toml se load karne ki koshish karega
try:
    if "GEMINI_API_KEY" in st.secrets:
        GEMINI_API_KEY = st.secrets["GEMINI_API_KEY"]
    else:
        GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

    if not GEMINI_API_KEY:
        st.error("⚠️ **Error:** Gemini API Key nahi mila. Apne key ko Streamlit secrets (`.streamlit/secrets.toml`) ya environment variable mein set karein.")
        st.stop()

    genai.configure(api_key=GEMINI_API_KEY)
except Exception as e:
    st.error(f"Error configuring Gemini API: {e}")
    st.stop()

# Initialize the generative model
MODEL_NAME = 'gemini-2.5-flash'
try:
    model = genai.GenerativeModel(MODEL_NAME)
except Exception as e:
    st.error(f"Error loading model {MODEL_NAME}: {e}")
    st.stop()

# --- 3. Utility Functions ---

# Helper function for Urdu display (Right-to-Left)
def display_urdu_rtl(text):
    """Displays Urdu text in Right-to-Left format using Markdown."""
    st.markdown(f'<div style="text-align: right; direction: rtl; font-size: 18px;">{text}</div>', unsafe_allow_html=True)

# Function to Extract Text from PDF (Use st.cache_data for efficiency)
@st.cache_data(show_spinner="PDF se text nikaal raha hoon...")
def extract_text_from_pdf(pdf_file_path):
    """Extracts text from a given PDF file."""
    text = ""
    try:
        with open(pdf_file_path, 'rb') as file:
            reader = PyPDF2.PdfReader(file)
            for page_num in range(len(reader.pages)):
                text += reader.pages[page_num].extract_text() or ""
    except FileNotFoundError:
        return None
    except Exception as e:
        st.error(f"Error extracting text from PDF: {e}")
        return None
    return text

# Function to Load Data from Excel (Use st.cache_data for efficiency)
@st.cache_data(show_spinner="Excel data load kar raha hoon...")
def load_data_from_excel(excel_file_path):
    """Loads law data from an Excel file into a pandas DataFrame."""
    try:
        df = pd.read_excel(excel_file_path)
        if df.columns is not None and len(df.columns) >= 2:
            df.columns = ['Section Number', 'Description']
        return df
    except FileNotFoundError:
        return None
    except Exception as e:
        st.error(f"Error loading data from Excel: {e}")
        return None

# --- 4. Main Data/RAG Source Loading ---
PPC_PDF_PATH = "PPC.pdf"
CRPC_EXCEL_PATH = "CrPC.xlsx"

# Data loading
ppc_text = extract_text_from_pdf(PPC_PDF_PATH)
crpc_df = load_data_from_excel(CRPC_EXCEL_PATH)

if not ppc_text or crpc_df is None:
    st.warning("PPC PDF ya CrPC Excel data load nahi ho saka. Chatbot sirf general knowledge par jawab dega. Please check if PPC.pdf and CrPC.xlsx are in the same folder.")

crpc_text = ""
if crpc_df is not None:
    crpc_text = "Criminal Procedure Code (CrPC) Sections:\n"
    for index, row in crpc_df.iterrows():
        section_num_str = str(row['Section Number']) if pd.notna(row['Section Number']) else "Unknown"
        description_str = str(row['Description']) if pd.notna(row['Description']) else "No description"
        crpc_text += f"Section {section_num_str}: {description_str}\n"

# Full context for RAG/System Instruction
FULL_LAW_CONTEXT = f"""
Aap Pakistan Criminal Law (PPC aur CrPC) ke mutalliq ek expert chatbot hain.
Aapke paas yeh qanooni ma'loomaat hai. Aap sirf isi ma'loomaat ka istemaal karein.

--- Pakistan Penal Code (PPC) Text ---
{ppc_text[:35000] if ppc_text else 'PPC text not available.'}

--- Criminal Procedure Code (CrPC) Data ---
{crpc_text[:10000] if crpc_text else 'CrPC data not available.'}

In ma'loomaat ka istemaal karte hue user ke sawaalon ke jawab dein.
Agar jawab Urdu mein pocha gaya hai, toh Urdu mein jawab dein. Jawab hamesha helpful, qanooni, aur relevant hona chahiye.
"""

# --- 5. RAG/Analysis Functions ---

def get_law_details(section_num, law_text, law_name, law_context, lang='en'):
    prompt = f"""
    Aap PPC/CrPC ke expert hain.
    User ka sawaal hai: {law_name} ki Section {section_num} ke baare mein bataiye.
    Aapka sirf kaam {law_name} ki Section {section_num} ki mukhhtasir aur wazeh tafseel dena hai.
    PPC/CrPC Context: {law_context}
    Agar yeh section maujood nahi hai, toh bataiye.
    Jawab {lang} mein hona chahiye.
    """
    try:
        response = model.generate_content(prompt)
        return response.text
    except Exception as e:
        return f"Model se jawab haasil nahi ho saka: {e}"

def analyze_case(case_description, full_context, lang='en'):
    prompt = f"""
    Aap Pakistan Criminal Law ke expert hain. Aapka kaam case ki haalat ka analysis karna aur
    mutaliqa PPC aur CrPC ki dafa'aat (sections) batana hai.
    Sawaal/Case: "{case_description}"
    PPC/CrPC Context: {full_context}
    Task: Is case par PPC aur CrPC ki kaunsi sections lagoo ho sakti hain, wazahat ke saath bataiye.
    Jawab {lang} mein hona chahiye.
    """
    try:
        response = model.generate_content(prompt)
        return response.text
    except Exception as e:
        return f"Model se jawab haasil nahi ho saka: {e}"

def process_query_and_respond(user_input):
    response_lang = 'ur' if any(word in user_input.lower() for word in ['urdu', 'اردو', 'kya hai', 'bataiye', 'zaroorat']) else 'en'
    section_match = re.search(r'(PPC|CrPC)\s*(?:section|sec|dafa|دفعہ|\s*)\s*(\d+)', user_input, re.IGNORECASE)

    if section_match:
        law_prefix = section_match.group(1).upper()
        section_num = section_match.group(2)
        law_text_context = ""
        law_name = ""

        if law_prefix == 'CRPC' and crpc_text:
            law_text_context = crpc_text
            law_name = 'Criminal Procedure Code (CrPC)'
        elif law_prefix == 'PPC' and ppc_text:
            law_text_context = ppc_text
            law_name = 'Pakistan Penal Code (PPC)'
        else:
            return "Maaf kijiye, qanoon ka text file se load nahi ho saka ya aapki di hui law (PPC/CrPC) maujood nahi hai. (Sorry, the law text could not be loaded or the specified law is not available.)"

        return get_law_details(section_num, law_text_context, law_name, FULL_LAW_CONTEXT, lang=response_lang)

    else: # Assume it's a general question or case description
        if ppc_text and crpc_df is not None:
             return analyze_case(user_input, FULL_LAW_CONTEXT, lang=response_lang)
        else:
             st.session_state.chat_session.send_message(user_input)
             return st.session_state.chat_session.last_response.text

# --- 6. Streamlit Chat Interface Logic ---

if "messages" not in st.session_state:
    st.session_state.messages = []
    st.session_state.messages.append({"role": "assistant", "content": "Assalam-o-Alaikum! Main aapka Pakistan Criminal Law Assistant hoon. Main PPC ya CrPC ki sections ke bare mein bata sakta hoon ya kisi case ka tajawezi (suggestive) analysis de sakta hoon. Aap apna sawaal poochein. (Please ask your question.)"})

if "chat_session" not in st.session_state:
    st.session_state.chat_session = model.start_chat(
        history=[],
        system_instruction=FULL_LAW_CONTEXT
    )

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        if message["role"] == "assistant" and any(word in message["content"].lower() for word in ['اردو', 'ur', 'maaf kijiye', 'assalam-o-alaikum']):
            display_urdu_rtl(message["content"])
        else:
            st.markdown(message["content"])

if prompt := st.chat_input("Apna sawaal likhiye (PPC 302 ya ek case ki wazahat)"):
    st.chat_message("user").markdown(prompt)
    st.session_state.messages.append({"role": "user", "content": prompt})

    with st.spinner("Jawab de raha hoon..."):
        response_text = process_query_and_respond(prompt)

    with st.chat_message("assistant"):
        if any(word in response_text.lower() for word in ['اردو', 'ur', 'maaf kijiye', 'assalam-o-alaikum']):
            display_urdu_rtl(response_text)
        else:
            st.markdown(response_text)

    st.session_state.messages.append({"role": "assistant", "content": response_text})