\# Text Summarizer (Gemini + Streamlit)



!\[App screenshot](screenshot.png)



A simple web app that summarizes text using Google's Gemini API.



\## Features

\- Paste text, upload a .txt or .pdf file, or paste a web page link

\- Multiple summary formats, lengths, and output languages

\- Handles very long text by summarizing it in chunks

\- Word counts and a download button



\## How to run

1\. Install Python 3.9+

2\. pip install -r requirements.txt

3\. Get a free API key from https://aistudio.google.com/app/apikey

4\. Set the key (Windows): set GEMINI\_API\_KEY=your-key-here

5\. Run: streamlit run summarizer\_gemini.py



\## Notes

\- Never share your API key or put it in the code.

\- Gemini model names change over time. If you see "model not found", update the MODEL line.

