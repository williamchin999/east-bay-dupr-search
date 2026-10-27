# Build from the repo root so the build context includes src/ and data/:
#   docker build -f deploy/Dockerfile -t rally-rating-lookup .
FROM python:3.12-slim
WORKDIR /app
COPY src ./src
COPY data ./data
ENV HOST=0.0.0.0 PORT=8000
EXPOSE 8000
USER nobody
CMD ["python3", "src/server.py"]
