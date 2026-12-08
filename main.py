#!/usr/bin/env python3
import logging
import sys
from notes_to_post.agentops import inputs, result_line
from notes_to_post.config import Config
from notes_to_post.models import Usage


def main(argv=None):
    logging.basicConfig(level=logging.INFO,format='%(levelname)s %(message)s',stream=sys.stderr)
    usage = Usage()
    success, message, deliverable = False, 'Run failed', None
    try:
        config = Config.load()
        args = inputs(config.root,argv)
        if args.check_config:
            config.validate_model()
            from notes_to_post.vision import prepare
            import shutil
            if not shutil.which('dot'):
                raise ValueError('Graphviz dot is missing')
            message = 'Local configuration valid (API access and video dependencies are not verified)'
        else:
            from notes_to_post.pipeline import execute
            deliverable = execute(config,args,usage)
            message = 'Local preview generated' if args.dry_run else 'Post generated and pushed to GitHub'
        success = True
    except (Exception,KeyboardInterrupt) as exc:
        message = str(exc) if isinstance(exc,(ValueError,RuntimeError,FileNotFoundError)) else f'Run failed ({type(exc).__name__}); inspect local configuration'
        logging.error('%s',message)
    print(result_line(success,message,usage,deliverable),flush=True)
    return 0 if success else 1


if __name__ == '__main__':
    sys.exit(main())
