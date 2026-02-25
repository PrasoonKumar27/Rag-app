from datetime import datetime
import json
from extensions import db


class User(db.Model):
    __tablename__ = "users"
    id            = db.Column(db.Integer, primary_key=True)
    name          = db.Column(db.String(120), nullable=False)
    email         = db.Column(db.String(200), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    role          = db.Column(db.String(20), nullable=False, default="user")
    is_active     = db.Column(db.Boolean, default=True, nullable=False)
    created_at    = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    documents    = db.relationship("Document",    backref="owner", lazy=True, cascade="all, delete-orphan")
    chat_history = db.relationship("ChatHistory", backref="user",  lazy=True, cascade="all, delete-orphan")

    def to_dict(self):
        return {"id":self.id,"name":self.name,"email":self.email,
                "role":self.role,"is_active":self.is_active,
                "created_at":self.created_at.isoformat()}


class Document(db.Model):
    __tablename__ = "documents"
    id                = db.Column(db.Integer, primary_key=True)
    user_id           = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    filename          = db.Column(db.String(256), nullable=False)
    original_filename = db.Column(db.String(256), nullable=False)
    file_type         = db.Column(db.String(10),  nullable=False)
    upload_time       = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    chunk_count       = db.Column(db.Integer, default=0)
    vector_index_path = db.Column(db.String(512), nullable=True)
    file_size         = db.Column(db.Integer, default=0)
    status            = db.Column(db.String(20), default="processing")
    source_url        = db.Column(db.String(2048), nullable=True)  # for URL/YouTube ingestion

    def to_dict(self):
        return {"id":self.id,"user_id":self.user_id,"filename":self.original_filename,
                "file_type":self.file_type,"upload_time":self.upload_time.isoformat(),
                "chunk_count":self.chunk_count,"file_size":self.file_size,
                "status":self.status,"source_url":self.source_url}


class ChatHistory(db.Model):
    __tablename__ = "chat_history"
    id                 = db.Column(db.Integer, primary_key=True)
    user_id            = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    session_id         = db.Column(db.String(64), nullable=True, index=True)  # conversation grouping
    question           = db.Column(db.Text, nullable=False)
    answer             = db.Column(db.Text, nullable=False)
    source_chunks      = db.Column(db.Text, nullable=True)
    source_documents   = db.Column(db.Text, nullable=True)
    mode               = db.Column(db.String(30), default="document_grounded")
    confidence         = db.Column(db.Float, default=0.0)
    input_tokens       = db.Column(db.Integer, default=0)
    output_tokens      = db.Column(db.Integer, default=0)
    latency_ms         = db.Column(db.Integer, default=0)
    cost_usd           = db.Column(db.Float, default=0.0)
    cached             = db.Column(db.Boolean, default=False)
    share_token        = db.Column(db.String(64), unique=True, nullable=True, index=True)
    timestamp          = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    document_filter_id = db.Column(db.Integer, db.ForeignKey("documents.id"), nullable=True)

    feedback = db.relationship("Feedback", backref="chat", uselist=False, cascade="all, delete-orphan")

    def to_dict(self):
        return {"id":self.id,"user_id":self.user_id,"session_id":self.session_id,
                "question":self.question,"answer":self.answer,
                "source_chunks": json.loads(self.source_chunks) if self.source_chunks else [],
                "source_documents": json.loads(self.source_documents) if self.source_documents else [],
                "mode":self.mode,"confidence":self.confidence,
                "input_tokens":self.input_tokens,"output_tokens":self.output_tokens,
                "latency_ms":self.latency_ms,"cost_usd":self.cost_usd,
                "cached":self.cached,"share_token":self.share_token,
                "timestamp":self.timestamp.isoformat(),
                "feedback": self.feedback.rating if self.feedback else None}


class Feedback(db.Model):
    __tablename__ = "feedback"
    id         = db.Column(db.Integer, primary_key=True)
    chat_id    = db.Column(db.Integer, db.ForeignKey("chat_history.id"), nullable=False, index=True)
    user_id    = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    rating     = db.Column(db.String(10), nullable=False)  # "up" | "down"
    comment    = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {"id":self.id,"chat_id":self.chat_id,"rating":self.rating,
                "comment":self.comment,"created_at":self.created_at.isoformat()}


class SemanticCache(db.Model):
    __tablename__ = "semantic_cache"
    id           = db.Column(db.Integer, primary_key=True)
    question     = db.Column(db.Text, nullable=False)
    answer       = db.Column(db.Text, nullable=False)
    embedding    = db.Column(db.Text, nullable=False)   # JSON float array
    source_chunks= db.Column(db.Text, nullable=True)
    mode         = db.Column(db.String(30), default="document_grounded")
    confidence   = db.Column(db.Float, default=0.0)
    doc_ids_key  = db.Column(db.String(256), nullable=True)  # sorted doc id set
    hits         = db.Column(db.Integer, default=0)
    created_at   = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {"id":self.id,"question":self.question,"hits":self.hits,
                "created_at":self.created_at.isoformat()}


class LLMUsage(db.Model):
    __tablename__ = "llm_usage"
    id            = db.Column(db.Integer, primary_key=True)
    user_id       = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True, index=True)
    provider      = db.Column(db.String(20), nullable=False)
    model         = db.Column(db.String(60), nullable=False)
    input_tokens  = db.Column(db.Integer, default=0)
    output_tokens = db.Column(db.Integer, default=0)
    cost_usd      = db.Column(db.Float, default=0.0)
    latency_ms    = db.Column(db.Integer, default=0)
    cached        = db.Column(db.Boolean, default=False)
    endpoint      = db.Column(db.String(50), nullable=True)  # "ask", "ingest", etc.
    timestamp     = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def to_dict(self):
        return {"id":self.id,"provider":self.provider,"model":self.model,
                "input_tokens":self.input_tokens,"output_tokens":self.output_tokens,
                "cost_usd":self.cost_usd,"latency_ms":self.latency_ms,
                "cached":self.cached,"timestamp":self.timestamp.isoformat()}


class SystemLog(db.Model):
    __tablename__ = "system_logs"
    id        = db.Column(db.Integer, primary_key=True)
    level     = db.Column(db.String(10), nullable=False)
    action    = db.Column(db.String(100), nullable=False)
    user_id   = db.Column(db.Integer, nullable=True)
    details   = db.Column(db.Text, nullable=True)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def to_dict(self):
        return {"id":self.id,"level":self.level,"action":self.action,
                "user_id":self.user_id,"details":self.details,
                "timestamp":self.timestamp.isoformat()}


class TokenBlocklist(db.Model):
    __tablename__ = "token_blocklist"
    id         = db.Column(db.Integer, primary_key=True)
    jti        = db.Column(db.String(36), nullable=False, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
