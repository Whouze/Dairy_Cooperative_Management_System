from flask import jsonify, g
from config.supabase_client import supabase_service
from config.settings import settings

class MasterService:
    @staticmethod
    def get_all_anggota():
        response = supabase_service.table("Anggota")\
                    .select('id_anggota, nama, no_kartu, desa_anggota, kelompok_pos')\
                    .order('nama')\
                    .limit(1000)\
                    .execute()
        return response.data

    @staticmethod
    def get_all_anggota_non_registrasi():
        response = supabase_service.table("Anggota_non_registrasi")\
                    .select('id, nama, no_kartu, desa_anggota, kelompok_pos')\
                    .order('nama')\
                    .limit(500)\
                    .execute()
        return response.data

    @staticmethod
    def get_all_grades():
        response = supabase_service.table("Grade")\
                    .select('id_grade, nama_grade, harga_per_liter, deskripsi')\
                    .order('nama_grade')\
                    .execute()
        return response.data