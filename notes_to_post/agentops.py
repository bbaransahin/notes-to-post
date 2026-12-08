import argparse
import json
import os
from pathlib import Path


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def inputs(root, argv=None):
    parser = Parser(description='Turn handwritten notes into a published educational post')
    parser.add_argument('--image')
    parser.add_argument('--source')
    parser.add_argument('--example', action='store_true')
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--retry-publication', metavar='RUN_KEY')
    parser.add_argument('--check-config', action='store_true')
    args = parser.parse_args(argv)
    args.dry_run = args.dry_run or os.getenv('NOTES_TO_POST_DRY_RUN') == '1'
    if args.retry_publication or args.check_config:
        return args
    if args.example:
        images = sorted(p for p in (root / 'examples').iterdir() if p.suffix.lower() in {'.jpg', '.jpeg', '.png', '.webp'})
        if len(images) != 1:
            raise ValueError('Example mode requires exactly one image in examples/')
        args.image = str(images[0])
        args.source = (root / 'examples/source.txt').read_text().strip()
    elif os.getenv('AGENT_INPUTS_FILE') and not args.image and not args.source:
        manifest = Path(os.environ['AGENT_INPUTS_FILE'])
        if not manifest.is_absolute() or manifest.stat().st_size > 65536:
            raise ValueError('AGENT_INPUTS_FILE must be an absolute path to a small JSON manifest')
        data = json.loads(manifest.read_text())
        if not isinstance(data, dict) or set(data) != {'Notes', 'Source'}:
            raise ValueError('Manifest requires exactly the case-sensitive keys Notes and Source')
        args.image, args.source = data['Notes'], data['Source']
        if not isinstance(args.image, str) or not Path(args.image).is_absolute():
            raise ValueError('Notes must be an absolute image path')
    if not isinstance(args.image, str) or not args.image.strip() or not Path(args.image).is_file():
        raise ValueError('Notes image is missing or is not a regular file')
    if not isinstance(args.source, str) or not args.source.strip() or len(args.source) > 8192:
        raise ValueError('Source must be a nonempty HTTP(S) URL')
    from .sources import validate_url
    validate_url(args.source)  # Syntax only: source network failure is recoverable.
    return args


def result_line(success, message, usage, text=None):
    result = {'success': success, 'message': message, **usage.fields()}
    if text:
        result['result'] = {'type': 'text', 'text': text}
    return '@@AGENT_RESULT' + json.dumps(result, ensure_ascii=False, separators=(',', ':'))
