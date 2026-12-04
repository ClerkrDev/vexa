#!/bin/sh
# Converts Edda v0.2 (danish-foundation-models/edda-v0.2, Apache-2.0, a fine-tune of
# Whisper large-v3-turbo) to the CTranslate2 format faster-whisper loads. Runs once;
# the result stays in the models volume. Pinned: the model revision, and CTranslate2
# 4.8.0, the version the transcription server itself runs (its uv.lock).
set -eu
OUT=/models/edda-v0.2-ct2
REV=698f8d04b5970f963d31c4079c05a76fa7f4f5bb
if [ -f "$OUT/model.bin" ]; then
  echo "edda-convert: $OUT is there, nothing to do"
  exit 0
fi
pip install --no-cache-dir --quiet \
  "ctranslate2==4.8.0" "transformers==4.46.3" "torch==2.5.1" \
  --extra-index-url https://download.pytorch.org/whl/cpu
rm -rf "$OUT.tmp"
ct2-transformers-converter \
  --model danish-foundation-models/edda-v0.2 --revision "$REV" \
  --output_dir "$OUT.tmp" \
  --copy_files tokenizer.json preprocessor_config.json \
  --quantization float16
mv "$OUT.tmp" "$OUT"
echo "edda-convert: done, $(du -sh "$OUT" | cut -f1)"
