import os
import re
import subprocess
import argparse

# --- Configuration ---
WORD_LIMIT = 450000
INPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "input_docx")
OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output_md")

# --- Regex Patterns ---
# Cleanup patterns
CLEANUP_PATTERNS = [
    r"Документ предоставлен КонсультантПлюс.*",
    r"Дата сохранения:.*"
]

# Heading conversion patterns
HEADING_RULES = [
    (r"^Раздел ([IVXLCDM\d]+.*)", r"# Раздел \1"),
    (r"^Глава (\d+.*)", r"## Глава \1"),
    (r"^Статья (\d+.*)", r"### Статья \1"),
]

def count_words(text):
    """Simple word count by splitting on whitespace."""
    return len(text.split())

def clean_pandoc_formatting(text):
    """Remove extra bold asterisks sometimes added by Pandoc in headings."""
    # Specifically targeting line-start headings that might be wrapped in **
    text = re.sub(r"^(\#{1,3})\s+\*\*+(.*?)\*\*+", r"\1 \2", text, flags=re.MULTILINE)
    return text

def convert_headings(text):
    """Convert legal structure (Раздел/Глава/Статья) to Markdown headers."""
    lines = text.splitlines()
    new_lines = []
    
    for line in lines:
        stripped_line = line.strip()
        # Clean up Pandoc's bolding first if it's a whole line
        match_bold = re.match(r"^\*\*+(.*?)\*\*+$", stripped_line)
        if match_bold:
            stripped_line = match_bold.group(1)
            
        processed = False
        for pattern, replacement in HEADING_RULES:
            if re.match(pattern, stripped_line, re.IGNORECASE):
                new_line = re.sub(pattern, replacement, stripped_line, flags=re.IGNORECASE)
                new_lines.append(new_line)
                processed = True
                break
        
        if not processed:
            new_lines.append(line)
            
    return clean_pandoc_formatting("\n".join(new_lines))

def apply_cleanup(text):
    """Remove legal system artifacts and metadata."""
    for pattern in CLEANUP_PATTERNS:
        text = re.sub(pattern, "", text, flags=re.MULTILINE)
    
    # TOC Removal: seek "Глава 1" or "Статья 1" Case Insensitive
    toc_match = re.search(r"(?:\n|^)(\#{1,3}\s+)?(Глава|Статья)\s+1\b", text, re.IGNORECASE)
    if toc_match:
        text = text[toc_match.start():]
        
    return text.strip()

def smart_split(text, original_name):
    """Split text into parts based on word limit and logical headers."""
    words = text.split()
    if len(words) <= WORD_LIMIT:
        return [text]

    parts = []
    current_pos = 0
    part_num = 1
    
    # We look for split points: # Раздел, ## Глава, ### Статья
    # We prefer larger headers first
    split_points = [m.start() for m in re.finditer(r"^(# Раздел|## Глава|### Статья)", text, re.MULTILINE)]
    
    if not split_points:
        # Fallback if no logical headers found: just split hard (should not happen with legal docs)
        return [text[i:i + WORD_LIMIT*10] for i in range(0, len(text), WORD_LIMIT*10)]

    while current_pos < len(text):
        target_end_pos = current_pos + (len(text) - current_pos) # Init with remaining
        
        # Estimate how many characters are in WORD_LIMIT (rough avg 8 chars per word)
        char_limit = WORD_LIMIT * 10
        potential_end = current_pos + char_limit
        
        if potential_end < len(text):
            # Find the best split point before potential_end
            best_split = current_pos
            for sp in split_points:
                if current_pos < sp <= potential_end:
                    best_split = sp
                elif sp > potential_end:
                    break
            
            if best_split > current_pos:
                target_end_pos = best_split
            else:
                # If no split point found in this range, find the NEXT one even if it's over limit 
                # or split at next article if possible.
                next_split = next((sp for sp in split_points if sp > current_pos), len(text))
                target_end_pos = next_split

        part_text = text[current_pos:target_end_pos].strip()
        if part_text:
            header = f"*Примечание: Это часть {part_num} документа {original_name}.*\n\n"
            parts.append(header + part_text)
            part_num += 1
            
        current_pos = target_end_pos
        if current_pos >= len(text):
            break

    return parts

def process_file(file_path):
    """Convert a single file using Pandoc and apply custom processing."""
    base_name = os.path.basename(file_path)
    output_base = os.path.splitext(base_name)[0]
    
    # Check if file has already been processed (either as a single file or part1)
    single_out = os.path.join(OUTPUT_DIR, f"{output_base}.md")
    part1_out = os.path.join(OUTPUT_DIR, f"{output_base}_part1.md")
    
    if os.path.exists(single_out) or os.path.exists(part1_out):
        return "skipped"

    print(f"--- Обработка: {base_name} ---")
    
    try:
        # 1. Pandoc Conversion to Markdown
        result = subprocess.run([
            'pandoc', 
            '-f', 'docx' if file_path.endswith('.docx') else 'rtf' if file_path.endswith('.rtf') else 'txt',
            '-t', 'markdown-simple_tables-multiline_tables-grid_tables', 
            '--wrap=none', 
            file_path
        ], capture_output=True, text=True, check=True, encoding='utf-8')
        
        md_text = result.stdout
        
        # 2. Cleanup and Heading Conversion
        md_text = apply_cleanup(md_text)
        md_text = convert_headings(md_text)
        
        # 3. Smart Splitting
        parts = smart_split(md_text, base_name)
        
        # 4. Save
        for idx, part in enumerate(parts):
            suffix = f"_part{idx+1}" if len(parts) > 1 else ""
            out_name = f"{output_base}{suffix}.md"
            out_path = os.path.join(OUTPUT_DIR, out_name)
            
            with open(out_path, 'w', encoding='utf-8') as f:
                f.write(part)
            
            word_count = count_words(part)
            print(f"Сохранено: {out_name} ({word_count} слов)")
        return "processed"
            
    except subprocess.CalledProcessError as e:
        print(f"ОШИБКА: Pandoc не смог обработать {base_name}: {e.stderr}")
        return "error"
    except Exception as e:
        print(f"ОШИБКА: Непредвиденная ошибка при обработке {base_name}: {str(e)}")
        return "error"

def main():
    if not os.path.exists(INPUT_DIR):
        os.makedirs(INPUT_DIR)
    if not os.path.exists(OUTPUT_DIR):
        os.makedirs(OUTPUT_DIR)
        
    files = [f for f in os.listdir(INPUT_DIR) if f.lower().endswith(('.docx', '.rtf', '.txt'))]
    
    if not files:
        print(f"Файлы не найдены в {INPUT_DIR}")
        return
        
    print(f"Найдено {len(files)} файлов. Начинаю конвертацию...")
    processed_count = 0
    skipped_count = 0
    
    for file in files:
        status = process_file(os.path.join(INPUT_DIR, file))
        if status == "processed":
            processed_count += 1
        elif status == "skipped":
            skipped_count += 1
            
    print("\n--- Итоги ---")
    if processed_count > 0:
        print(f"Успешно обработано: {processed_count} файлов.")
    if skipped_count > 0:
        print(f"Пропущено (уже существуют): {skipped_count} файлов.")
    if processed_count == 0 and skipped_count > 0:
        print("Все файлы уже сконвертированы и находятся в папке назначения.")
    print("Готово!")

if __name__ == "__main__":
    main()
