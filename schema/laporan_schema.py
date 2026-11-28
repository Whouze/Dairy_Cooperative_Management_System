from pydantic import BaseModel
from typing import Optional


class CreateLaporanSchema(BaseModel):
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    id_anggota: Optional[str] = None
    judul_laporan: Optional[str] = None
    catatan_laporan: Optional[str] = None
    jenis_laporan: Optional[str] = None


class UpdateLaporanSchema(BaseModel):
    jenis_laporan: Optional[str] = None
    catatan_laporan: Optional[str] = None
    judul_laporan: Optional[str] = None


class ExportDirectSchema(BaseModel):
    start: str
    end: str
    id_anggota: Optional[str] = None
    judul_laporan: Optional[str] = None
