"""Panduan fallback lokal untuk masalah yang belum tercakup Knowledge Base."""

from __future__ import annotations

import re
from typing import Any

from core.research_models import UNKNOWN, LocalKnowledgeAssessment, OfflineGuidance


def _has_any(text: str, keywords: tuple[str, ...]) -> bool:
    lowered = text.lower()
    return any(keyword in lowered for keyword in keywords)


def _has_phrase(text: str, phrases: tuple[str, ...]) -> bool:
    """Cocokkan frasa sebagai kata utuh (mencegah salah cocok substring)."""
    lowered = text.lower()
    for phrase in phrases:
        pattern = r"(?<!\w)" + re.escape(phrase) + r"(?!\w)"
        if re.search(pattern, lowered):
            return True
    return False


_NEGATION_TOKENS = {"tidak", "bukan", "belum", "tanpa", "no", "not", "jangan"}
_CLAUSE_BOUNDARIES = {"dan", "atau", "tetapi", "tapi", "namun", "sedangkan", "melainkan"}


def _split_clauses(text: str) -> list[str]:
    """Pecah teks per klausa; koma/titik-koma/titik juga jadi batas."""
    clauses: list[str] = []
    current: list[str] = []
    # tokenisasi sambil mempertahankan penanda batas klausa dari punctuation
    for part in re.split(r"[,\.;:!\?\n]+", text.lower()):
        words = re.findall(r"[a-z0-9_]+", part)
        seg: list[str] = []
        for token in words:
            if token in _CLAUSE_BOUNDARIES:
                if seg:
                    clauses.append(" ".join(seg))
                    seg = []
                continue
            seg.append(token)
        if seg:
            clauses.append(" ".join(seg))
    return clauses


def _has_liquid_evidence(text: str, phrases: tuple[str, ...]) -> bool:
    """Deteksi paparan cairan dengan menghormati negasi lokal.

    Prioritas keamanan: false-positive (terlalu hati-hati) lebih aman daripada
    false-negative (melewatkan paparan cairan). Negasi hanya menekan deteksi
    bila token negasi langsung memodifikasi frasa cairan (mis. "tidak terkena
    air", "tanpa cairan", "bukan karena tumpah air"). Negasi pada bagian klausa
    yang tidak terkait cairan ("terkena air, tombol power tidak berfungsi")
    tidak menekan.
    """
    clauses = _split_clauses(text)
    for phrase in sorted(phrases, key=lambda p: len(p.split()), reverse=True):
        phrase_words = re.findall(r"[a-z0-9_]+", phrase.lower())
        if not phrase_words:
            continue
        for clause in clauses:
            tokens = clause.split()
            n = len(phrase_words)
            for i in range(len(tokens) - n + 1):
                if tokens[i:i + n] == phrase_words:
                    window = tokens[max(0, i - 4):i]
                    negated = False
                    for j, tok in enumerate(window):
                        if tok in _NEGATION_TOKENS:
                            between = window[j + 1:]
                            # "tanpa/tidak/bukan + cairan" (negasi langsung)
                            if not between:
                                negated = True
                                break
                            # "tidak/bukan/belum + terkena/kena/ada/karena/pernah + ... + cairan"
                            if any(w in {"terkena", "kena", "ada", "karena", "pernah", "paparan"} for w in between):
                                negated = True
                                break
                    if not negated:
                        return True
    return False

def _detect_topic(assessment: LocalKnowledgeAssessment) -> str:
    """Tentukan topik panduan dari kategori lokal dan kata kunci pengguna."""
    text = assessment.original_text or ""
    categories = set(assessment.related_categories)

    # Kerusakan akibat cairan diprioritaskan karena langkah keselamatannya
    # berbeda dan mendesak (jangan dinyalakan/diisi daya). Negasi per klausa
    # dihormati ("tidak terkena air" tidak memicu topik liquid).
    if _has_liquid_evidence(
        text,
        (
            "terkena air",
            "kena air",
            "terkena cairan",
            "kena cairan",
            "tumpah air",
            "tumpah cairan",
            "tersiram",
            "terendam",
            "kebasahan",
            "ketumpahan",
            "tumpahan air",
            "tumpahan cairan",
            "air",
            "cairan",
            "water",
            "liquid",
            "minuman",
            "kopi",
            "teh",
            "soda",
        ),
    ):
        return "liquid"

    if "storage_disk" in categories:
        return "storage"
    if "overheating" in categories:
        return "thermal"

    if _has_any(
        text,
        (
            "power",
            "daya",
            "charger",
            "baterai",
            "battery",
            "cas",
            "mengisi",
            "tombol",
            "listrik",
            "adaptor",
            "tidak menyala",
            "tidak mau menyala",
            "tidak mau hidup",
            "tidak bisa menyala",
            "tidak bisa hidup",
            "mati total",
            "ga mau nyala",
            "gak mau nyala",
            "tidak hidup",
        ),
    ):
        return "power"
    if _has_any(
        text,
        (
            "layar",
            "monitor",
            "hitam",
            "blank",
            "kedip",
            "flicker",
            "display",
            "resolusi",
        ),
    ):
        return "display"
    if _has_any(
        text,
        (
            "panas",
            "overheat",
            "suhu",
            "kipas",
            "fan",
            "thermal",
            "mati mendadak",
            "shutdown",
        ),
    ):
        return "thermal"
    if _has_any(
        text,
        (
            "disk",
            "hardisk",
            "hard disk",
            "hdd",
            "ssd",
            "penyimpanan",
            "file",
            "boot",
            "chkdsk",
            "freeze",
            "lemot",
        ),
    ):
        return "storage"
    return "unknown"


def _base_limitations() -> list[str]:
    return [
        "Panduan ini bersifat umum dan belum diverifikasi dengan sumber eksternal.",
        "Panduan bukan diagnosis dan tidak digunakan sebagai evidence atau input UCS.",
        "Jika ragu atau masalah berlanjut, gunakan bantuan teknisi/service center.",
    ]


def _base_warnings() -> list[str]:
    return [
        "Jangan membongkar perangkat internal tanpa kompetensi dan alat yang sesuai.",
        "Jangan melakukan flash BIOS/EC, registry hack, atau menghapus partisi.",
        "Jangan menyalakan perangkat jika terlihat baterai menggembung, terbakar, atau tercium bau hangus.",
    ]


def _cost_estimate(depends_on: list[str]) -> dict[str, Any]:
    """Estimasi biaya transparan tanpa mengarang angka.

    Knowledge Base belum menyimpan data harga komponen/jasa dalam Rupiah,
    sehingga status ditandai ``not_estimated`` dan pemeriksaan teknisi
    diperlukan sebelum biaya dapat dipastikan.
    """
    return {
        "status": "not_estimated",
        "currency": "IDR",
        "label": "Belum dapat diestimasikan",
        "breakdown": {
            "inspection": "Belum dapat diestimasikan",
            "replacement": "Belum dapat diestimasikan",
            "repair": "Belum dapat diestimasikan",
        },
        "depends_on": list(depends_on),
        "reason": (
            "Belum tersedia data harga komponen dan jasa yang dapat ditelusuri pada "
            "Knowledge Base, sehingga angka biaya tidak ditampilkan."
        ),
        "inspection_required": True,
        "note": (
            "Biaya merupakan perkiraan yang bergantung pada merek, model laptop, "
            "ketersediaan komponen, dan jasa teknisi."
        ),
    }


def _guidance_content(topic: str) -> dict[str, Any]:
    if topic == "liquid":
        return {
            "summary": (
                "Deskripsi mengarah pada kemungkinan kerusakan akibat paparan cairan yang "
                "memengaruhi komponen internal atau jalur tombol power. Kerusakan spesifik "
                "belum dapat dipastikan tanpa pemeriksaan teknisi."
            ),
            "possible_causes": [
                "Kemungkinan cairan mengenai keyboard, jalur tombol power, konektor daya, atau komponen internal.",
                "Kemungkinan korosi/oksidasi pada jalur daya akibat cairan.",
                "Kemungkinan tombol power fisik atau jalur konektor daya terganggu oleh cairan.",
            ],
            "checks": [
                "Matikan laptop segera jika masih menyala, lalu lepaskan charger dan perangkat eksternal (USB, dock, kartu memori).",
                "Jangan mencoba menyalakan atau mengisi daya laptop kembali setelah terkena cairan.",
                "Jangan menghubungkan kembali charger untuk menguji apakah laptop menyala.",
                "Jangan mengeringkan dengan panas langsung (hair dryer, setrika, oven, atau sinar matahari terik).",
                "Posisikan laptop dengan ventilasi menghadap bawah agar sisa cairan dapat mengalir keluar.",
                "Catat jenis cairan, waktu kejadian, dan apakah laptop sempat menyala setelah kejadian.",
            ],
            "solutions": [
                "Serahkan ke teknisi untuk pemeriksaan menyeluruh (keyboard, tombol power, konektor, dan komponen internal).",
                "Pemeriksaan teknisi diperlukan untuk menentukan apakah kerusakan berada pada keyboard, tombol power, konektor, atau komponen internal.",
                "Jika data penting dibutuhkan, diskusikan dengan teknisi opsi pemulihan data sebelum perbaikan komponen.",
            ],
            "clarifying_questions": [
                "Jenis cairan apa yang mengenai laptop dan sudah berapa lama?",
                "Apakah laptop sempat dinyalakan atau diisi daya setelah kejadian?",
                "Apa merek dan model laptop untuk memperkirakan komponen terdampak?",
            ],
            "extra_warnings": [
                "Jangan terus menekan tombol power atau mencoba menyalakan laptop berulang kali setelah terkena cairan.",
                "Jangan melepas baterai internal sendiri; serahkan pembongkaran pada teknisi.",
                "Jangan melakukan pengeringan dengan panas langsung karena dapat merusak komponen lebih lanjut.",
            ],
            "cost_depends_on": [
                "kerusakan akibat cairan pada motherboard/komponen internal",
                "keyboard",
                "tombol power",
                "konektor daya",
                "komponen lain yang ikut terdampak",
            ],
        }
    if topic == "power":
        return {
            "summary": (
                "Keluhan mengarah pada masalah daya atau perangkat tidak menyala. "
                "Penyebab pasti belum dapat ditentukan dari informasi yang ada."
            ),
            "possible_causes": [
                "Kemungkinan adaptor/charger atau kabel daya tidak berfungsi.",
                "Kemungkinan baterai kosong atau bermasalah.",
                "Kemungkinan tombol power fisik (termasuk bila menyatu dengan keyboard) macet atau tidak merespons.",
                "Kemungkinan konektor daya atau komponen internal bermasalah.",
            ],
            "checks": [
                "Pastikan adaptor terpasang kuat dan outlet listrik berfungsi.",
                "Coba adaptor/kabel daya lain yang diketahui berfungsi bila tersedia.",
                "Perhatikan lampu indikator atau suara kipas saat tombol power ditekan.",
                "Jika tombol power menyatu dengan keyboard dan tidak merespons, coba tombol power alternatif bila tersedia tanpa memaksa.",
                "Lepas perangkat eksternal (USB, dock, kartu memori) lalu coba nyalakan kembali.",
                "Jika baterai dapat dilepas pengguna, coba nyalakan dengan adaptor tanpa baterai.",
            ],
            "solutions": [
                "Gunakan adaptor resmi dengan daya yang sesuai.",
                "Biarkan perangkat terhubung ke adaptor beberapa saat sebelum mencoba menyalakan.",
                "Jika tidak ada reaksi sama sekali, hentikan percobaan dan hubungi service center.",
            ],
            "clarifying_questions": [
                "Apa merek dan model laptop?",
                "Apakah lampu indikator menyala saat adaptor dipasang?",
                "Apakah adaptor dan baterai diketahui berfungsi?",
            ],
            "extra_warnings": [
                "Jangan menekan tombol power berulang kali secara paksa bila tidak merespons.",
            ],
            "cost_depends_on": [
                "adaptor/charger",
                "baterai",
                "tombol power",
                "konektor daya",
                "motherboard",
            ],
        }
    if topic == "display":
        return {
            "summary": (
                "Keluhan mengarah pada masalah tampilan/layar. "
                "Penyebab pasti belum dapat ditentukan tanpa pemeriksaan langsung."
            ),
            "possible_causes": [
                "Kemungkinan panel layar atau kabel fleksibel display bermasalah.",
                "Kemungkinan backlight/inverter atau komponen grafis terganggu.",
                "Kemungkinan pengaturan atau driver grafis tidak sesuai.",
            ],
            "checks": [
                "Sambungkan laptop ke monitor eksternal bila tersedia.",
                "Naikkan kecerahan layar dan coba kombinasi tombol fungsi untuk layar eksternal.",
                "Perhatikan apakah ada suara boot atau lampu indikator saat perangkat dinyalakan.",
                "Pastikan kabel display/monitor eksternal terpasang dengan benar.",
            ],
            "solutions": [
                "Gunakan monitor eksternal untuk menentukan apakah masalah ada pada panel laptop.",
                "Jika tampilan muncul di monitor eksternal, cadangkan data sebelum meminta perbaikan.",
                "Jika layar tetap gelap, hubungi teknisi untuk pemeriksaan panel/kabel display.",
            ],
            "clarifying_questions": [
                "Apakah layar sama sekali gelap atau hanya redup?",
                "Apakah tampilan muncul saat dihubungkan ke monitor eksternal?",
                "Apakah ada suara kipas atau lampu indikator saat dinyalakan?",
            ],
            "cost_depends_on": [
                "panel LCD/LED",
                "kabel fleksibel display",
                "inverter/backlight",
                "komponen grafis",
            ],
        }
    if topic == "thermal":
        return {
            "summary": (
                "Keluhan mengarah pada suhu berlebih atau performa menurun. "
                "Penyebab pasti belum dapat ditentukan dari deskripsi saja."
            ),
            "possible_causes": [
                "Kemungkinan penumpukan debu pada kipas/heatsink.",
                "Kemungkinan pasta termal kering atau tidak merata.",
                "Kemungkinan sirkulasi udara terhalang atau beban kerja terlalu tinggi.",
            ],
            "checks": [
                "Perhatikan apakah kipas berputar sangat kencang atau udara keluar panas.",
                "Gunakan laptop di permukaan keras dengan ventilasi yang tidak tertutup.",
                "Pantau suhu dengan aplikasi monitoring resmi bila tersedia.",
                "Catat apakah masalah muncul saat idle atau saat beban berat.",
            ],
            "solutions": [
                "Hentikan beban berat sementara dan biarkan perangkat mendingin.",
                "Bersihkan debu pada ventilasi luar tanpa membongkar perangkat.",
                "Jika masalah berulang, minta teknisi memeriksa pendingin dan pasta termal.",
            ],
            "clarifying_questions": [
                "Kapan masalah muncul: saat idle atau saat bermain game/rendering?",
                "Apakah kipas terdengar sangat kencang?",
                "Apakah perangkat pernah mati mendadak?",
            ],
            "cost_depends_on": [
                "kipas pendingin",
                "pasta termal",
                "heatsink",
                "komponen yang mengalami panas berlebih",
            ],
        }
    if topic == "storage":
        return {
            "summary": (
                "Keluhan mengarah pada masalah penyimpanan/disk. "
                "Kerusakan disk belum dapat dipastikan tanpa pemeriksaan."
            ),
            "possible_causes": [
                "Kemungkinan media penyimpanan (HDD/SSD) mengalami penurunan kesehatan.",
                "Kemungkinan bad sector atau gangguan file system.",
                "Kemungkinan kabel/konektor atau kontroler disk bermasalah.",
            ],
            "checks": [
                "Cadangkan data penting terlebih dahulu jika perangkat masih bisa menyala.",
                "Periksa ruang penyimpanan yang tersisa dan tanda error disk di sistem.",
                "Perhatikan apakah sistem sering freeze, lambat, atau gagal boot.",
                "Jika tersedia, periksa kesehatan disk dengan alat resmi produsen.",
            ],
            "solutions": [
                "Utamakan backup data sebelum melakukan perbaikan apa pun.",
                "Jangan memformat atau menghapus partisi tanpa backup.",
                "Jika muncul error disk berulang atau SMART warning, hubungi service center.",
            ],
            "clarifying_questions": [
                "Apakah sistem masih bisa boot?",
                "Apakah ada pesan error disk atau SMART warning?",
                "Apakah data penting sudah dicadangkan?",
            ],
            "cost_depends_on": [
                "media penyimpanan (HDD/SSD)",
                "kabel/konektor SATA",
                "kontroler disk",
            ],
        }
    return {
        "summary": (
            "Masalah belum dapat diklasifikasikan ke kategori lokal yang tersedia. "
            "Penyebab dan solusi spesifik belum dapat dipastikan."
        ),
        "possible_causes": [
            "Kemungkinan penyebab belum dapat ditentukan dari deskripsi yang ada.",
        ],
        "checks": [
            "Catat gejala secara rinci: kapan muncul, apa yang berubah, dan pesan error yang terlihat.",
            "Coba pemeriksaan dasar daya, layar eksternal, dan suhu perangkat.",
            "Pilih gejala manual pada daftar aplikasi jika ada yang mendekati.",
            "Simpan data penting bila perangkat masih dapat digunakan.",
        ],
        "solutions": [
            "Gunakan pemilihan gejala manual untuk melanjutkan diagnosis lokal.",
            "Jika masalah berulang atau mengganggu pekerjaan, hubungi teknisi/service center.",
        ],
        "clarifying_questions": [
            "Apa merek dan model perangkat?",
            "Sejak kapan masalah muncul dan apa yang berubah sebelumnya?",
            "Pesan error atau tanda fisik apa yang terlihat?",
        ],
        "cost_depends_on": [
            "komponen yang belum dapat dipastikan",
        ],
    }


def build_offline_guidance(assessment: LocalKnowledgeAssessment) -> OfflineGuidance:
    """Susun panduan fallback lokal yang aman dan bukan diagnosis."""
    topic = _detect_topic(assessment)
    content = _guidance_content(topic)
    knowledge_status = assessment.knowledge_status or UNKNOWN

    limitations = _base_limitations()
    if knowledge_status == UNKNOWN:
        limitations.insert(
            0,
            "Knowledge Base lokal belum memiliki gejala/kategori yang cukup untuk masalah ini.",
        )
    else:
        limitations.insert(
            0,
            "Panduan ini hanya pelengkap karena cakupan lokal belum lengkap atau masih ambigu.",
        )

    warnings = _base_warnings() + list(content.get("extra_warnings") or [])

    return OfflineGuidance(
        summary=content["summary"],
        checks=list(content["checks"]),
        solutions=list(content["solutions"]),
        safety_warnings=warnings,
        clarifying_questions=list(content["clarifying_questions"]),
        confidence="low",
        limitations=limitations,
        is_diagnosis=False,
        ucs_eligible=False,
        sources=[],
        source_status="local_fallback",
        status_note=(
            "Tidak ada pencarian internet pada tahap ini. "
            "Panduan berasal dari template fallback lokal, bukan riset eksternal."
        ),
        knowledge_status=knowledge_status,
        topic=topic,
        possible_causes=list(content.get("possible_causes") or []),
        cost_estimate=_cost_estimate(list(content.get("cost_depends_on") or [])),
    )
