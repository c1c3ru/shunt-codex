#!/usr/bin/env python3
"""Explicit, sequential evaluation of installed local models on synthetic fixtures."""
import argparse
import json
from pathlib import Path
import platform
import statistics
import sys
import tempfile
import time

from validate import fixture, QUESTION, grade, grade_draft, read_diagnostics, shunt, error_hints
from resources import Sampler


def spread(values):
    return {'median': statistics.median(values), 'min': min(values), 'max': max(values),
            'pstdev': statistics.pstdev(values)} if values else None


def summary(rows):
    result = []
    keys = sorted({(r['model'], r['task'], r['num_ctx']) for r in rows})
    for model, task, ctx in keys:
        group = [r for r in rows if (r['model'], r['task'], r['num_ctx']) == (model, task, ctx)]
        successful = [r for r in group if r['status'] == 'completed']
        result.append({'model': model, 'task': task, 'num_ctx': ctx, 'runs': len(group),
                       'correct': sum(r.get('correct', False) for r in group),
                       'failures': len(group)-len(successful),
                       'seconds': spread([r['seconds'] for r in successful]),
                       'tokens_comparable_only_within_model': True})
    return result


def schedule(args):
    if args.sequence == 'grouped':
        return [(model, task, iteration) for model in args.models for task in args.tasks for iteration in range(args.repeats)]
    return [(model, task, iteration) for iteration in range(args.repeats)
            for model in (args.models if iteration % 2 == 0 else list(reversed(args.models))) for task in args.tasks]


def run(args):
    tags = shunt.local_models(shunt.request('/api/tags', timeout=5))
    available = {m.get('name') or m.get('model'): m for m in tags}
    if not set(args.models) <= set(available):
        raise ValueError('Select installed local models only; no automatic download')
    version = shunt.request('/api/version', timeout=5).get('version')
    rows = []
    with tempfile.TemporaryDirectory(prefix='shunt-local-eval-') as temporary:
        root = Path(temporary)
        for ctx in args.contexts:
            for case in args.cases:
                _, expected = fixture(root, case)
                files, size = shunt.collect(root, ['service.py'])
                for model, task, iteration in schedule(args):
                    row = {'model': model, 'digest': available[model].get('digest'), 'task': task,
                           'num_ctx': ctx, 'case': case, 'iteration': iteration,
                           'think': args.think, 'cache': 'disabled', 'sequence': args.sequence, 'warm_state': 'repeat_candidate' if args.sequence == 'grouped' and iteration > 0 else 'uncontrolled'}
                    sampler = Sampler(args.sample_interval, args.pid) if args.resources else None
                    if sampler:
                        sampler.idle()
                    started = time.monotonic()
                    try:
                        instruction = QUESTION if task == 'read' else 'Return only Python code: one pytest test function with the assertion helper_0(2) == 2. No imports or Markdown.'
                        def call():
                            return shunt.delegate(task, model, instruction, files, size, args.timeout,
                                                  args.num_predict, json_output=task == 'read', num_ctx=ctx,
                                                  think={'default': None, 'true': True, 'false': False}[args.think])
                        if sampler:
                            with sampler:
                                answer = call()
                        else:
                            answer = call()
                        row.update(status='completed', correct=grade(answer['content'], expected) if task == 'read' else grade_draft(answer['content']),
                                   metrics=answer['metrics'])
                        row['metrics_complete'] = all(answer['metrics'].get(key) is not None for key in
                            ('worker_input_tokens', 'worker_output_tokens', 'total_seconds', 'load_seconds', 'prompt_eval_seconds', 'eval_seconds'))
                        if task == 'read':
                            row['diagnostics'] = read_diagnostics(answer['content'], expected)
                    except KeyboardInterrupt:
                        row.update(status='interrupted', correct=False)
                    except (OSError, ValueError, TypeError, AttributeError) as exc:
                        row.update(status='failed', correct=False, error_type=type(exc).__name__, hints=error_hints(str(exc)))
                    row['seconds'] = round(time.monotonic()-started, 3)
                    if sampler and hasattr(sampler, 'elapsed'):
                        row['resources'] = sampler.report()
                    rows.append(row)
                    # Each line is a durable partial result; never emit source or generated content.
                    print(json.dumps({'event': 'run', **row}), flush=True)
                    if row['status'] == 'interrupted':
                        print(json.dumps({'event':'interrupted', 'summary':summary(rows), 'runs':len(rows)}), flush=True)
                        return 130
    report = {'event': 'summary', 'ollama_version': version, 'python_version': platform.python_version(),
              'system': platform.system(), 'machine': platform.machine(), 'cpu_count': __import__('os').cpu_count(),
              'plugin_version': shunt.VERSION, 'summary': summary(rows),
              'all_correct': all(row['correct'] for row in rows), 'runs': len(rows),
              'all_metrics_complete': all(row.get('metrics_complete', False) for row in rows),
              'limitations': ['Synthetic narrow rubric; AST checked, generated code never executed.',
                              'Tokenizers differ; no monetary comparison or Codex savings measured.',
                              'Prompt cache and model residency uncontrolled; no cold-start claim.']}
    print(json.dumps(report), flush=True)
    return 0 if report['all_correct'] and report['all_metrics_complete'] else 3


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true')
    parser.add_argument('--models', nargs='+', required=True)
    parser.add_argument('--contexts', nargs='+', type=int, choices=(4096, 8192, 16384, 32768), default=[4096, 16384])
    parser.add_argument('--cases', nargs='+', type=int, choices=(0, 1, 2), default=[0, 1, 2])
    parser.add_argument('--tasks', nargs='+', choices=('read', 'draft'), default=['read', 'draft'])
    parser.add_argument('--repeats', type=int, choices=range(3, 6), default=3)
    parser.add_argument('--timeout', type=int, choices=range(1, 601), default=300)
    parser.add_argument('--num-predict', type=int, choices=range(128, 4097), default=1024)
    parser.add_argument('--think', choices=('default', 'true', 'false'), default='default')
    parser.add_argument('--sequence', choices=('grouped','interleaved'), default='grouped')
    parser.add_argument('--resources', action='store_true')
    parser.add_argument('--sample-interval', type=float, default=1.0)
    parser.add_argument('--pid', type=int)
    args = parser.parse_args()
    if not args.run:
        parser.error('Use --run to authorize bounded local inference')
    if not 0.1 <= args.sample_interval <= 60 or args.pid is not None and args.pid <= 0:
        parser.error('Invalid sampling interval or PID')
    try:
        return run(args)
    except KeyboardInterrupt:
        print(json.dumps({'event':'interrupted', 'status':'interrupted'}),flush=True)
        return 130
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        print(json.dumps({'event': 'failed', 'error_type': type(exc).__name__, 'hints': error_hints(str(exc))}))
        return 1


if __name__ == '__main__':
    sys.exit(main())
