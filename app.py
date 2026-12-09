import os
import re
import requests
import streamlit as st
from dotenv import load_dotenv
from google import genai

# Load API key
load_dotenv()
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

# Page config
st.set_page_config(page_title="GitHub Repository Code Explainer", page_icon="🔍", layout="wide")
st.title("🔍 GitHub Repository Code Explainer")
st.markdown("Paste any public GitHub repository URL to get an instant architectural breakdown, tech stack analysis, and file-by-file explanation.")

# Helper function to extract owner and repo name
def parse_github_url(url):
    match = re.search(r"github\.com/([^/]+)/([^/]+)", url)
    if match:
        owner = match.group(1)
        repo = match.group(2).replace(".git", "")
        return owner, repo
    return None, None

# Helper function to fetch repo structure and key files
def fetch_repo_data(owner, repo):
    headers = {"User-Agent": "github-repository-code-explainer"}
    token = os.getenv("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    api_url = f"https://api.github.com/repos/{owner}/{repo}/git/trees/main?recursive=1"
    response = requests.get(api_url, headers=headers, timeout=15)

    if response.status_code == 404:
        api_url = f"https://api.github.com/repos/{owner}/{repo}/git/trees/master?recursive=1"
        response = requests.get(api_url, headers=headers, timeout=15)

    if response.status_code != 200:
        try:
            gh_msg = response.json().get("message", response.text[:200])
        except Exception:
            gh_msg = response.text[:200]
        return None, f"Could not fetch repository (GitHub {response.status_code}): {gh_msg}"
        

    tree = response.json().get("tree", [])
    
    # Filter useful code and documentation files
    allowed_extensions = (".py", ".js", ".ts", ".jsx", ".tsx", ".java", ".cpp", ".c", ".html", ".css", ".md", ".json")
    ignored_dirs = ("node_modules/", "venv/", ".git/", "dist/", "build/")
    
    file_paths = [
        item["path"] for item in tree 
        if item["type"] == "blob" 
        and item["path"].endswith(allowed_extensions)
        and not item["path"].startswith(ignored_dirs)
    ]

    # Limit to first 15 relevant files so we stay fast and within token limits
    selected_files = file_paths[:15]
    code_bundle = f"Repository Structure:\n" + "\n".join(file_paths[:40]) + "\n\n--- FILE CONTENTS ---\n"

    branch = "main" if "main" in api_url else "master"
    for path in selected_files:
        raw_url = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{path}"
        file_res = requests.get(raw_url)
        if file_res.status_code == 200:
            # Truncate very large files to first 3000 characters
            content = file_res.text[:3000]
            code_bundle += f"\nFile: {path}\n```\n{content}\n```\n"

    return code_bundle, None

# UI Input
repo_url = st.text_input("Enter GitHub Repository URL:", placeholder="https://github.com/username/repository")

if st.button("Explain Repository", type="primary"):
    if not repo_url:
        st.warning("Please enter a GitHub URL.")
    else:
        owner, repo = parse_github_url(repo_url)
        if not owner or not repo:
            st.error("Invalid GitHub URL format.")
        else:
            with st.spinner(f"Fetching files from {owner}/{repo}..."):
                repo_context, error = fetch_repo_data(owner, repo)
                
            if error:
                st.error(error)
            else:
                st.session_state["repo_context"] = repo_context
                with st.spinner("Analyzing codebase with AI..."):
                    prompt = f"""
                    You are an expert senior software architect. Analyze the following GitHub repository structure and code files, and provide a clear, structured explanation:
                    1. **Project Overview**: What does this project do and what problem does it solve?
                    2. **Tech Stack & Dependencies**: Languages, frameworks, and key libraries used.
                    3. **Architecture & Workflow**: How do the files connect and how does data flow through the app?
                    4. **Key Files Breakdown**: Briefly explain the purpose of the main files.

                    Repository Data:
                    {repo_context}
                    """
                    response = client.models.generate_content(
                        model="gemini-3.5-flash-lite",
                        contents=prompt
                    )
                    st.session_state["explanation"] = response.text

# Display Results
if "explanation" in st.session_state:
    st.markdown("---")
    st.markdown(st.session_state["explanation"])

    # Interactive Follow-up Q&A Feature (Great for live demos!)
    st.markdown("---")
    st.subheader("💬 Ask a Question About This Codebase")
    user_question = st.text_input("Ask anything (e.g., 'Where is authentication handled?' or 'How do I run this locally?'):")
    if st.button("Ask AI") and user_question:
        with st.spinner("Searching codebase..."):
            qa_prompt = f"""
            Based ONLY on the following repository context, answer the user's question clearly and concisely.
            
            Repository Data:
            {st.session_state['repo_context']}
            
            User Question: {user_question}
            """
            qa_response = client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=qa_prompt
            )
            st.info(qa_response.text)