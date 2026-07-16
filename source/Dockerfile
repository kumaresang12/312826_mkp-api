FROM python:3.12
WORKDIR /app
COPY config /app/config
COPY routes /app/routes
COPY schemas /app/schemas
COPY services /app/services
COPY connector /app/connector
COPY resolvers /app/resolvers
# COPY auth /app/auth
COPY main.py /app/main.py
COPY graphqlSchema.py /app/graphqlSchema.py
COPY requirements.txt /app/requirements.txt
RUN apt-get -y update
RUN pip3 install --upgrade pip
RUN pip3 install -U -r /app/requirements.txt
RUN chmod +x main.py
EXPOSE 8030
CMD ["python","main.py"]
