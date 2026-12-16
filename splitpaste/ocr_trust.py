"""Release-maintainer pins, independent of OCR download sources.

Populate only after verification through a trusted publisher channel; review
the complete file manifest of a verified extraction. Never trust a digest
from a mirror, end-user import, or an existing install. Empty means disabled.
"""

# RapidOCR-json v0.2.0 publisher checksum, verified against the original .7z bytes:
# https://github.com/hiroi-sora/RapidOCR-json/releases/tag/v0.2.0
ARCHIVE_SHA256: dict[str, str] = {
    ".7z": "7ad9b283d03436c6cd0296723188699299cb4e5cf9140b410c59543aa5793c40",
}

# Complete file manifest from that verified archive, extracted with verified 7zr 26.06.
PACK_FILE_SHA256: dict[str, str] = {
    "RapidOCR-json_v0.2.0/RapidOCR-json.exe":
        "616bd43a4672ee9fcf4d1ca607d7d9ec413b45d489482064d97e00a7efa9d76e",
    "RapidOCR-json_v0.2.0/cmd.txt":
        "3168bc7b866a41323a3b605bfa011e57fe1fda6c4ff3334619ad65afdef8bf4f",
    "RapidOCR-json_v0.2.0/models/ch_PP-OCRv3_det_infer.onnx":
        "3439588c030faea393a54515f51e983d8e155b19a2e8aba7891934c1cf0de526",
    "RapidOCR-json_v0.2.0/models/ch_PP-OCRv3_rec_infer.onnx":
        "897a3ededb38fee0dae2c1ccee38241f37df202c9509e3abca02e9217c5ee615",
    "RapidOCR-json_v0.2.0/models/ch_PP-OCRv4_det_infer.onnx":
        "d2a7720d45a54257208b1e13e36a8479894cb74155a5efe29462512d42f49da9",
    "RapidOCR-json_v0.2.0/models/ch_ppocr_mobile_v2.0_cls_infer.onnx":
        "e47acedf663230f8863ff1ab0e64dd2d82b838fceb5957146dab185a89d6215c",
    "RapidOCR-json_v0.2.0/models/configs.txt":
        "85a152b127b27188b8fac92368a73b6f8c92cfc5b4c191f68f00836f5fb1250c",
    "RapidOCR-json_v0.2.0/models/dict_chinese.txt":
        "28b2362ad4ab2dc38769aa72feb535e3a9ddb3fd2a7585a05920e6393b1dc7f7",
    "RapidOCR-json_v0.2.0/models/dict_chinese_cht.txt":
        "832551fee1f2fbc97508772d81ebdc8dba12c00de97a35c71c9ddf43ddac1a83",
    "RapidOCR-json_v0.2.0/models/dict_cyrillic.txt":
        "369a82c6c8c479784a5d726448b83b1eafb5fef0a4129a5eaa3929625ddcd132",
    "RapidOCR-json_v0.2.0/models/dict_en.txt":
        "5662df9d2d03f0e8ca0d3b0649d6acbab904b6a14b3d3521463c71c37c668ce3",
    "RapidOCR-json_v0.2.0/models/dict_japan.txt":
        "1dcfcb41eec90576a945b3084f22ade11ced506e24f14879245b071698f308e8",
    "RapidOCR-json_v0.2.0/models/dict_korean.txt":
        "aa1fdc8ae8f7cd40a0ec4edb472eb0421e11427e6ccfee9915440742c18b0a20",
    "RapidOCR-json_v0.2.0/models/ppocr_keys_v1.txt":
        "28b2362ad4ab2dc38769aa72feb535e3a9ddb3fd2a7585a05920e6393b1dc7f7",
    "RapidOCR-json_v0.2.0/models/rec_ch_PP-OCRv4_infer.onnx":
        "48fc40f24f6d2a207a2b1091d3437eb3cc3eb6b676dc3ef9c37384005483683b",
    "RapidOCR-json_v0.2.0/models/rec_chinese_cht_PP-OCRv3_infer.onnx":
        "19b4665a8617e1413788ef2701883716e9b910986598cc41f1250a53a629cac8",
    "RapidOCR-json_v0.2.0/models/rec_cyrillic_PP-OCRv3_infer.onnx":
        "b0b7517c2873452e62fc2105dcfafb334a944c0292c403970346dfb326d3ac5b",
    "RapidOCR-json_v0.2.0/models/rec_en_PP-OCRv3_infer.onnx":
        "6933432cf1754771a490a72a44a5bd513008e5b772f6da71c33726636ee812b0",
    "RapidOCR-json_v0.2.0/models/rec_japan_PP-OCRv3_infer.onnx":
        "d234a7591c39d4f5172c918199c81f7cc6a648759b134014940d2aca9b6c8152",
    "RapidOCR-json_v0.2.0/models/rec_korean_PP-OCRv3_infer.onnx":
        "c7b809fc88ef30b6b5a4bc4daa4703f5809c2bcba8a7ea393d48290a4cf53220",
}

# Standalone 7-Zip 26.06 7zr.exe, digest published with the exact release asset:
# https://github.com/ip7z/7zip/releases/expanded_assets/26.06
EXTRACTOR_SHA256 = "e80db2dad715a6c5adabe292d31ed54e11f4e9b99ca349827b50573b175891bc"
