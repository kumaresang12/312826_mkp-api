# ---------- Stage 1: Build ----------
FROM python:3.12-slim as builder

WORKDIR /build

# Copy all source + assets into builder
COPY . .

# Install dependencies into builder so we can run compileall
RUN pip install --no-cache-dir -r requirements.txt

# Compile all Python files to bytecode (pyc)
RUN python -O -m compileall -b .

# Remove all .py sources and __pycache__ dirs so only .pyc remain
RUN find . -type f -name "*.py" -delete && \
    find . -type d -name "__pycache__" -exec rm -rf {} +

# ---------- Stage 2: Final ----------
FROM python:3.12-slim

WORKDIR /app

# Copy only requirements and install them in final image
COPY --from=builder /build/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN apt-get update && apt-get install -y git

# Copy compiled bytecode but NOT the .py sources
# First copy all non-Python assets:
COPY --from=builder /build/config ./config
COPY --from=builder /build/routes ./routes
COPY --from=builder /build/schemas ./schemas
COPY --from=builder /build/services ./services
# COPY --from=builder /build/auth ./auth
COPY --from=builder /build/connector ./connector
COPY --from=builder /build/resolvers ./resolvers
# Now copy only compiled .pyc files:
# For single .py files:
COPY --from=builder /build/downloads ./downloads
COPY --from=builder /build/main.pyc ./main.pyc
COPY --from=builder /build/graphqlSchema.pyc ./graphqlSchema.pyc

RUN mkdir /app/downloads
ENV PYTHONUNBUFFERED=1

# Make sure your main script entry is compiled
EXPOSE 8030

# Tell Python to run the compiled file:
CMD ["python","main.pyc"]
