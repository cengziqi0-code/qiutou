FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY qiutou qiutou
COPY web web
COPY data/companies.json data/lexicon.json data/jobs-seed.json data/
COPY scripts scripts
COPY pyproject.toml pytest.ini README.md LICENSE ./

EXPOSE 8787
CMD ["python", "-m", "qiutou", "--host", "0.0.0.0", "--no-browser"]
