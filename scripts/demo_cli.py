import argparse
import uuid

from app.config import get_settings
from app.services.dialogflow_es import DialogflowESService


def main() -> None:
    parser = argparse.ArgumentParser(description='Demo CLI del agente conversacional')
    parser.add_argument('--text', required=True, help='Texto de entrada')
    args = parser.parse_args()
    service = DialogflowESService(get_settings())
    result = service.detect_text(args.text, session_id=str(uuid.uuid4()))
    print('Usuario:', result['text'])
    print('Intent:', result.get('metadata', {}).get('intent'))
    print('Respuesta:', result['response'])


if __name__ == '__main__':
    main()
