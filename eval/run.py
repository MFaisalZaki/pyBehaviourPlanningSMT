#!/usr/bin/env python3
"""Prepare and run the evaluation described by experiment.yaml with up-lab, or by
numerical.yaml or oversubscription.yaml with --experiment.

    eval/run.sh --smoke                  # a few small tasks, on this machine
    eval/run.sh --partition compute      # everything, prepared for Slurm; prints how to submit
    eval/run.sh --report                 # the reports of a collected experiment

Resolves the experiment (fetches the benchmarks, builds the environments of
the planners and of the behaviour-spaces stage) and writes one run directory
per task, variant and k. Every run goes through up-lab's stages: plan,
validate, behaviour-spaces. On this machine (--smoke, --local) the script then
executes them and writes the reports. For Slurm it submits nothing and prints
the command that does: it starts up-lab's controller job, which submits every
stage as job arrays and collects the results when the last one has ended.
--submit starts it right away; --report writes the reports afterwards.

Runs and stages that have a result are kept, so the command can be repeated
after a change to experiment.yaml.

Use eval/run.sh, which installs up-lab first; this script needs its environment.
"""

import argparse
from pathlib import Path

import pandas as pd
from up_lab.config import load_config
from up_lab.experiment import Experiment

HERE = Path(__file__).resolve().parent

# --smoke: small instances of instances.yaml, of a domain with resources and of one
# without, and two of numerical-instances.yaml.
SMOKE_TASKS = ['rovers/p0[1-2]', 'gripper/prob01', 'delivery/pfile1', 'rover/pfile1']
SMOKE_TIME = 60

INDICATORS = ['b_coverage', 'b_maxsum', 'b_maxmin', 'b_novelty']
SCORES = [f'behaviour-spaces.{name}' for name in INDICATORS]
INSTANCE = ['task', 'request', 'seed']


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--experiment', type=Path, default=HERE / 'experiment.yaml',
                        help='the experiment file (default: experiment.yaml next to this script)')
    parser.add_argument('--dir', type=Path, default=None,
                        help='the experiment directory (default: eval/experiments/<name>)')
    parser.add_argument('--smoke', action='store_true',
                        help=f'a check of the whole pipeline: two or three small tasks, '
                             f'{SMOKE_TIME} s per run, on this machine, in its own experiment directory')
    parser.add_argument('--local', action='store_true', help='run on this machine instead of Slurm')
    parser.add_argument('--workers', type=int, default=None, help='runs at a time on this machine')
    parser.add_argument('--submit', action='store_true',
                        help='also submit to Slurm: start the controller job that submits the job arrays')
    parser.add_argument('--report', action='store_true',
                        help='only write the reports of an experiment whose results are collected')
    parser.add_argument('--partition', help='Slurm partition')
    parser.add_argument('--qos', help='Slurm QOS')
    parser.add_argument('--account', help='Slurm account')
    parser.add_argument('--include', action='append', default=[], metavar='PATTERN',
                        help="run the tasks matching this fnmatch pattern on '<domain>/<problem>', "
                             "e.g. 'rovers/*', instead of those of instances.yaml; repeatable")
    parser.add_argument('--without', action='append', default=[], metavar='PLANNER',
                        help='leave out this planner of the experiment file and its variants, e.g. fi; repeatable')
    parser.add_argument('--max-per-domain', type=int, default=None, help='at most this many tasks per domain')
    return parser.parse_args(argv)


def configure(args: argparse.Namespace):
    """The experiment of experiment.yaml with the command line's changes."""
    config = load_config(args.experiment)
    if unknown := set(args.without) - {planner.name for planner in config.planners}:
        raise SystemExit(f'--without: no planner {sorted(unknown)} in {args.experiment}')
    config.planners = [planner for planner in config.planners if planner.name not in args.without]
    config.variants = [variant for variant in config.variants if variant.planner not in args.without]
    if args.smoke:
        config.name += '-smoke'
        config.limits.time = SMOKE_TIME
    if args.smoke or args.local:
        config.executor.kind = 'local'
    if args.workers:
        config.executor.workers = args.workers
    for option in ('partition', 'qos', 'account'):
        if getattr(args, option):
            setattr(config.executor.slurm, option, getattr(args, option))
    for benchmark in config.benchmarks:
        if args.include:   # from the whole collection, not from the instance list
            benchmark.include = args.include
            benchmark.manifest = None
        elif args.smoke:   # a few of the listed instances
            benchmark.include = SMOKE_TASKS
        if args.max_per_domain:
            benchmark.max_per_domain = args.max_per_domain
    return config


def solved(runs: pd.DataFrame) -> pd.Series:
    """Whether each run solved its instance: it returned at least k distinct
    valid plans. Each variant is judged on its own."""
    return runs['plans_distinct_valid'].fillna(0) >= runs['k']


def coverage_report(runs: pd.DataFrame) -> pd.DataFrame:
    """Per request, variant and domain: the instances solved (at least k
    distinct valid plans) and the runs, with a TOTAL row per request and variant."""
    table = runs.assign(solved=solved(runs))
    keys = ['request', 'variant']
    by_domain = table.groupby([*keys, 'domain']).agg(solved=('solved', 'sum'), runs=('run', 'size'))
    total = table.groupby(keys).agg(solved=('solved', 'sum'), runs=('run', 'size')).assign(domain='TOTAL')
    total = total.set_index('domain', append=True)
    table = pd.concat([by_domain, total]).reset_index()
    last = {'domain': lambda c: c.replace('TOTAL', '\uffff')}   # TOTAL after the domains
    return table.sort_values([*keys, 'domain'], key=lambda c: last.get(c.name, lambda x: x)(c), ignore_index=True)


def common_instances(runs: pd.DataFrame) -> pd.DataFrame:
    """The runs of the instances (task, request, seed) that every variant of
    the experiment solved, i.e. returned at least k distinct valid plans for."""
    variants = runs['variant'].nunique()
    done = runs[solved(runs)]
    count = done.groupby(INSTANCE)['variant'].transform('nunique')
    return done[count == variants]


def write_coverage(experiment: Experiment) -> Path:
    """Writes reports/coverage.csv: see coverage_report."""
    path = experiment.exp_dir / 'reports' / 'coverage.csv'
    path.parent.mkdir(exist_ok=True)
    coverage_report(experiment.tables()['runs']).to_csv(path, index=False)
    return path


def diversity_reports(experiment: Experiment) -> list[Path]:
    """Writes reports/diversity.csv (per commonly solved instance and variant:
    the plans scored and the indicators) and reports/diversity-summary.csv
    (per request and variant: the number of instances and the means)."""
    runs = experiment.tables()['runs']
    missing = [column for column in SCORES if column not in runs.columns]
    if missing:
        print(f'no diversity scores yet (no column {missing[0]}): the reports are left out')
        return []
    columns = ['domain', 'problem', *INSTANCE, 'variant', 'run', 'behaviour-spaces.dimensions',
               'plans_valid', 'plans_distinct_valid', *SCORES]
    common = common_instances(runs)[[c for c in columns if c in runs.columns]]
    common = common.rename(columns=lambda c: c.removeprefix('behaviour-spaces.'))
    common = common.sort_values(['request', 'domain', 'problem', 'seed', 'variant'])
    summary = (common.groupby(['request', 'variant'])
               .agg(instances=('task', 'size'), **{name: (name, 'mean') for name in INDICATORS})
               .round(4).reset_index())
    out = experiment.exp_dir / 'reports'
    out.mkdir(exist_ok=True)
    paths = [out / 'diversity.csv', out / 'diversity-summary.csv']
    common.to_csv(paths[0], index=False)
    summary.to_csv(paths[1], index=False)
    instances = common[INSTANCE].drop_duplicates()
    print(f'{len(instances)} of {len(runs[INSTANCE].drop_duplicates())} instances commonly solved')
    return paths


def report(experiment: Experiment) -> None:
    """The analyses, the reports of experiment.yaml, the exported tables and
    the diversity reports of a collected experiment."""
    experiment.analyze()
    experiment.report()
    experiment.export()
    write_coverage(experiment)
    diversity_reports(experiment)
    print(f'reports: {experiment.exp_dir / "reports"}\ntables: {experiment.exp_dir / "exports"}')


def main(argv=None) -> None:
    args = parse_args(argv)
    config = configure(args)
    experiment = Experiment(config, args.dir or HERE / 'experiments' / config.name)
    print(f'experiment directory: {experiment.exp_dir}')
    if args.report:
        report(experiment)
        return
    experiment.resolve()
    print(f'{len(experiment.build())} runs')
    uplab = HERE / '.venv' / 'bin' / 'uplab'
    without = ''.join(f' --without {name}' for name in args.without)
    after = (f'  {uplab} status {experiment.exp_dir}\n'
             f'  {HERE / "run.sh"} --experiment {args.experiment.resolve()}{without} --report --dir {experiment.exp_dir}')
    if config.executor.kind != 'local' and not args.submit:
        print(f'Nothing was submitted. To submit the runs, start up-lab\'s controller job:\n'
              f'  {uplab} run {experiment.exp_dir}\n'
              f'It submits every stage as job arrays and collects the results when every run has '
              f'ended. Then:\n{after}')
        return
    experiment.run()
    if config.executor.kind != 'local':
        print(f'The controller job is queued; it collects the results when every run has ended.\n{after}')
        return
    experiment.collect(jobs=config.executor.workers)
    report(experiment)


if __name__ == '__main__':
    main()
