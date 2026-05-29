import os
import re
import subprocess

# --- Configuration ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
INPUT_DIR = os.path.join(BASE_DIR, "input_md")
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")
OUTPUT_DIR = os.path.join(BASE_DIR, "output_docx")
DEFAULT_TEMPLATE = "gost_default.docx"

def extract_template_and_cleanup(content):
    """
    Извлекает 'template' из YAML frontmatter с помощью Regex и удаляет блок YAML.
    Возвращает (template_name, cleaned_content).
    """
    template_name = DEFAULT_TEMPLATE
    cleaned_content = content
    
    # Проверка наличия YAML frontmatter
    match = re.match(r"^---\s*\n(.*?)\n---\s*\n", content, re.DOTALL)
    if match:
        yaml_content = match.group(1)
        cleaned_content = content[match.end():]
        
        # Поиск "template: значение" через regex
        template_match = re.search(r"^template:\s*([^\n\r]+)", yaml_content, re.MULTILINE)
        if template_match:
            template_name = template_match.group(1).strip().strip('"').strip("'")
            if not template_name.endswith('.docx'):
                template_name += '.docx'
            
    return template_name, cleaned_content

def process_file(file_name):
    input_path = os.path.join(INPUT_DIR, file_name)
    output_name = os.path.splitext(file_name)[0] + ".docx"
    output_path = os.path.join(OUTPUT_DIR, output_name)
    
    if os.path.exists(output_path):
        return "skipped"
        
    print(f"--- Обработка: {file_name} ---")
    
    try:
        with open(input_path, 'r', encoding='utf-8') as f:
            content = f.read()
            
        template_name, cleaned_content = extract_template_and_cleanup(content)
        
        template_path = os.path.join(TEMPLATES_DIR, template_name)
        if not os.path.exists(template_path):
            print(f"Предупреждение: Шаблон '{template_name}' не найден. Использую шаблон по умолчанию.")
            template_path = os.path.join(TEMPLATES_DIR, DEFAULT_TEMPLATE)
            
        if not os.path.exists(template_path):
            print(f"Ошибка: Шаблон по умолчанию '{DEFAULT_TEMPLATE}' отсутствует в {TEMPLATES_DIR}")
            return "error"

        # Запуск pandoc через subprocess
        process = subprocess.Popen([
            'pandoc',
            '-f', 'markdown+raw_html',
            '-t', 'docx',
            f'--reference-doc={template_path}',
            '-o', output_path
        ], stdin=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8')
        
        _, stderr = process.communicate(input=cleaned_content)
        
        if process.returncode == 0:
            print(f"Успех: '{file_name}' собран в DOCX с использованием шаблона '{os.path.basename(template_path)}'")
            return "processed"
        else:
            print(f"Ошибка: Pandoc завершился с ошибкой: {stderr}")
            return "error"
            
    except Exception as e:
        print(f"Ошибка: Непредвиденный сбой при обработке {file_name}: {e}")
        return "error"

def main():
    # Проверка наличия директорий
    for d in [INPUT_DIR, TEMPLATES_DIR, OUTPUT_DIR]:
        if not os.path.exists(d):
            os.makedirs(d)
            
    files = [f for f in os.listdir(INPUT_DIR) if f.lower().endswith('.md')]
    
    if not files:
        print(f"Markdown-файлы не найдены в {INPUT_DIR}")
        return
        
    print(f"Найдено {len(files)} файлов. Начинаю обратную конвертацию...")
    processed_count = 0
    skipped_count = 0
    
    for f in files:
        status = process_file(f)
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