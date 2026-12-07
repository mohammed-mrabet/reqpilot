FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir -e ".[app]"
COPY app.py ./
COPY .streamlit ./.streamlit
COPY data ./data
COPY examples ./examples
EXPOSE 8501
# Pour le mode LLM : docker run -e GROQ_API_KEY=... -p 8501:8501 reqpilot
CMD ["streamlit", "run", "app.py", "--server.address=0.0.0.0"]
