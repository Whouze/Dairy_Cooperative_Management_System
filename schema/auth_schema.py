import re
from pydantic import BaseModel, EmailStr, field_validator
from typing import Optional

def validate_no_digits(value: str, field_name: str) -> str:
    if re.search(r'\d', value):
        raise ValueError(f'{field_name} tidak boleh mengandung angka')
    return value


class LoginSchema(BaseModel):
    email: EmailStr
    password: str

    @field_validator('password')
    @classmethod
    def password_not_empty(cls, v):
        if not v.strip():
            raise ValueError('Password tidak boleh kosong')
        return v


class RegisterSchema(BaseModel):
    email: EmailStr
    nama_lengkap: str

    @field_validator('nama_lengkap')
    @classmethod
    def nama_not_empty(cls, v):
        if not v.strip():
            raise ValueError('Nama lengkap tidak boleh kosong')
        return validate_no_digits(v, 'Nama lengkap')


class RegisterCompleteSchema(BaseModel):
    email: EmailStr
    session_token: str
    password: str
    tipe: str = 'anggota'
    nomor_kartu: Optional[str] = ''
    desa_anggota: Optional[str] = ''
    kelompok_pos: Optional[str] = ''
    tanggal_bergabung: Optional[str] = None

    @field_validator('password')
    @classmethod
    def password_min_length(cls, v):
        if len(v) < 6:
            raise ValueError('Password minimal 6 karakter')
        return v

    @field_validator('session_token')
    @classmethod
    def token_not_empty(cls, v):
        if not v.strip():
            raise ValueError('Session token tidak boleh kosong')
        return v

    @field_validator('desa_anggota')
    @classmethod
    def desa_no_digits(cls, v):
        if v:
            return validate_no_digits(v, 'Nama desa')
        return v

    @field_validator('tipe')
    @classmethod
    def tipe_must_be_anggota(cls, v):
        if v != 'anggota':
            raise ValueError('Registrasi mandiri hanya untuk anggota')
        return v
