from pydantic import BaseModel, field_validator
from typing import Optional


class CreatePembelianSchema(BaseModel):
    id_anggota: Optional[str] = None
    id_grade: int
    jumlah_susu: float
    simpan_pinjam: Optional[float] = 0
    kredit_sapi: Optional[float] = 0
    waserda: Optional[float] = 0
    transportasi: Optional[float] = 0
    nama_manual: Optional[str] = None
    no_kartu_manual: Optional[str] = None
    desa_manual: Optional[str] = None
    kelompok_pos_manual: Optional[str] = None

    @field_validator('jumlah_susu')
    @classmethod
    def jumlah_must_be_positive(cls, v):
        if v <= 0:
            raise ValueError('jumlah_susu harus lebih dari 0')
        return v

    @field_validator('nama_manual')
    @classmethod
    def nama_no_numbers(cls, v):
        if v is not None and any(c.isdigit() for c in v):
            raise ValueError('Nama anggota tidak boleh mengandung angka')
        return v

    @field_validator('desa_manual')
    @classmethod
    def desa_no_numbers(cls, v):
        if v is not None and any(c.isdigit() for c in v):
            raise ValueError('Nama desa tidak boleh mengandung angka')
        return v


class UpdatePembelianSchema(BaseModel):
    id_anggota_L: Optional[str] = None
    id_grade: Optional[int] = None
    jumlah_susu: Optional[float] = None
    simpan_pinjam: Optional[float] = None
    kredit_sapi: Optional[float] = None
    waserda: Optional[float] = None
    transportasi: Optional[float] = None

    @field_validator('jumlah_susu')
    @classmethod
    def jumlah_must_be_positive(cls, v):
        if v is not None and v <= 0:
            raise ValueError('jumlah_susu harus lebih dari 0')
        return v
