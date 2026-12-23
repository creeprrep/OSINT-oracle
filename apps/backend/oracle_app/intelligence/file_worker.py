import json
import sys

from oracle_app.intelligence.files import document_result, image_result


def main():
    module, filename = sys.argv[1:3]
    content = sys.stdin.buffer.read()
    try:
        result = (image_result if module == "image" else document_result)(content, filename)
        sys.stdout.buffer.write(result.model_dump_json().encode("utf-8"))
    except (ValueError, OSError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=True))


if __name__ == "__main__":
    main()
