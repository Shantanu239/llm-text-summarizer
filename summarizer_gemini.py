import re
import time

import requests
import streamlit as st
from bs4 import BeautifulSoup
from google import genai
from pypdf import PdfReader

client = genai.Client()  # reads GEMINI_API_KEY from your environment

MODEL = "gemini-3.5-flash"  # change if you get a "model not found" error

LONG_TEXT_WORDS = 6000   # texts longer than this are summarized in chunks
CHUNK_WORDS = 3000       # size of each chunk
MAX_WORDS = 45000        # safety limit so one click does not use too many requests

# Each format name maps to a clear instruction for the model.
FORMATS = {
    "Bullet points": "Write the summary as short bullet points.",
    "Short paragraph": "Write the summary as one short paragraph.",
    "One sentence": "Write the summary as exactly one sentence.",
    "Key takeaways + action items": (
        "Write two sections. First a section called 'Key takeaways' with bullet points. "
        "Then a section called 'Action items' listing who must do what and by when, "
        "if mentioned. If there are no action items, write 'None mentioned'."
    ),
    "Explain like I'm 10": (
        "Explain the main ideas in very simple words, as if talking to a 10-year-old. "
        "Use short sentences and no difficult terms."
    ),
    "Headline + summary": (
        "Start with a catchy one-line headline, then a blank line, "
        "then a short paragraph summary."
    ),
}


def call_model(prompt):
    """Send a prompt to Gemini. Retries a few times if the server is busy."""
    for attempt in range(4):
        try:
            response = client.models.generate_content(model=MODEL, contents=prompt)
            return response.text
        except Exception as e:
            msg = str(e)
            busy = any(code in msg for code in ["503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED"])
            if busy and attempt < 3:
                time.sleep(2 ** (attempt + 1))  # waits 2, 4, then 8 seconds
            else:
                raise


def summarize(text, style, length, language, original_words=None):
    """Make the final summary. original_words is the size of the ORIGINAL text,
    so the length limit is based on it even when we summarize notes."""
    base_words = original_words or len(text.split())
    percent = {"Very short": 0.15, "Medium": 0.30, "Detailed": 0.50}[length]
    max_words = max(10, int(base_words * percent))

    prompt = f"""Summarize the text below.

Format: {FORMATS[style]}
Length: Use no more than {max_words} words.
Language: Write everything in {language}, including any section titles.

Rules:
- Only use information from the text. Do not add anything new.
- Keep the most important ideas.
- Use simple, clear language.

Text:
{text}"""
    return call_model(prompt)


def summarize_chunk(chunk):
    """Turn one part of a long text into short notes."""
    prompt = f"""This is one part of a longer document. Write short notes of its key points.

Rules:
- Use bullet points, no more than 200 words.
- Only use information from this part. Do not add anything new.

Part:
{chunk}"""
    return call_model(prompt)


def split_into_chunks(words, size):
    """Cut a list of words into pieces of `size` words each."""
    return [" ".join(words[i:i + size]) for i in range(0, len(words), size)]


def run_summary(text, style, length, language, progress=None):
    """Summarize directly if short, or chunk by chunk if long."""
    words = text.split()

    if len(words) <= LONG_TEXT_WORDS:
        return summarize(text, style, length, language)

    chunks = split_into_chunks(words, CHUNK_WORDS)
    notes = []
    for i, chunk in enumerate(chunks, start=1):
        if progress:
            progress.progress(i / (len(chunks) + 1), text=f"Reading part {i} of {len(chunks)}...")
        notes.append(summarize_chunk(chunk))

    if progress:
        progress.progress(0.95, text="Combining the notes into your final summary...")
    combined = "\n\n".join(notes)
    return summarize(combined, style, length, language, original_words=len(words))


def count_words(text):
    # ignore symbols like "*" and "-" that are not real words
    return len([w for w in text.split() if any(c.isalnum() for c in w)])


def read_file(uploaded_file):
    """Return the text inside an uploaded .txt or .pdf file."""
    if uploaded_file.name.lower().endswith(".pdf"):
        reader = PdfReader(uploaded_file)
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n".join(pages)
    return uploaded_file.read().decode("utf-8", errors="ignore")


@st.cache_data(show_spinner=False)
def fetch_url(url):
    """Download a web page and return its main readable text."""
    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    headers = {"User-Agent": "Mozilla/5.0 (text-summarizer learning project)"}
    response = requests.get(url, headers=headers, timeout=15)
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")

    # remove parts that are not the main content
    for tag in soup(["script", "style", "nav", "footer", "header", "aside", "form", "noscript"]):
        tag.decompose()

    # prefer the <article> or <main> part of the page if it exists
    main = soup.find("article") or soup.find("main") or soup.body or soup
    text = main.get_text(separator=" ")
    return re.sub(r"\s+", " ", text).strip()


st.set_page_config(page_title="Text Summarizer", page_icon="📝")
st.title("📝 Text Summarizer")
st.write("Upload a file, paste a web link, or paste text, and get a short summary.")

uploaded = st.file_uploader("Upload a .txt or .pdf file (optional)", type=["txt", "pdf"])
url = st.text_input("Or paste a web page link", placeholder="https://en.wikipedia.org/wiki/Photosynthesis")
pasted = st.text_area("Or paste your text here", height=250)

# Priority: uploaded file, then web link, then pasted text.
text = ""
if uploaded:
    text = read_file(uploaded)
    st.info(f"Loaded {uploaded.name}: {count_words(text)} words")
elif url.strip():
    try:
        text = fetch_url(url.strip())
        st.info(f"Loaded web page: {count_words(text)} words")
    except Exception as e:
        st.error(f"Could not load that page: {e}")
else:
    text = pasted

# Safety limit for very large inputs
if len(text.split()) > MAX_WORDS:
    st.warning(f"This text is very long. Only the first {MAX_WORDS:,} words will be summarized.")
    text = " ".join(text.split()[:MAX_WORDS])

if len(text.split()) > LONG_TEXT_WORDS:
    parts = -(-len(text.split()) // CHUNK_WORDS)  # rounds up
    st.caption(f"Long text: it will be summarized in {parts} parts, then combined. This takes longer.")

col1, col2, col3 = st.columns(3)
with col1:
    style = st.selectbox("Format", list(FORMATS.keys()))
with col2:
    length = st.selectbox("Length", ["Very short", "Medium", "Detailed"], index=1)
with col3:
    language = st.selectbox("Language", ["English", "Hindi", "Marathi"])

if st.button("Summarize"):
    if not text.strip():
        st.warning("No text found. Upload a file, paste a link, or paste some text.")
    else:
        try:
            progress = st.progress(0.0, text="Starting...")
            summary = run_summary(text, style, length, language, progress)
            progress.empty()

            original_words = count_words(text)
            summary_words = count_words(summary)
            saved = round((1 - summary_words / original_words) * 100)

            m1, m2, m3 = st.columns(3)
            m1.metric("Original", f"{original_words} words")
            m2.metric("Summary", f"{summary_words} words")
            m3.metric("Shorter by", f"{saved}%")

            st.subheader("Summary")
            st.write(summary)

            st.download_button(
                label="⬇️ Download summary (.txt)",
                data=summary,
                file_name="summary.txt",
                mime="text/plain",
                on_click="ignore",
            )
        except Exception as e:
            st.error(f"Something went wrong: {e}")