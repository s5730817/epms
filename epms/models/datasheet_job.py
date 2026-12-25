from epms.extensions import db


class DatasheetJob(db.Model):
    __tablename__ = "datasheet_jobs"

    part_id = db.Column(db.Integer, primary_key=True)
    status = db.Column(db.String(16), nullable=False)
    filepath = db.Column(db.Text, nullable=True)
    keep_file = db.Column(db.Boolean, nullable=False)
    file_hash = db.Column(db.String(64), nullable=False)
    queued_at = db.Column(db.BigInteger, nullable=False)
    duplicate_part_id = db.Column(db.Integer, nullable=True)
    error = db.Column(db.String(256), nullable=True)
