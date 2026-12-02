"""Exercise runner stage selection with stand-in CMSSW commands and outputs."""
from pathlib import Path
import subprocess
import tempfile
import unittest


class ProductionStagesTest(unittest.TestCase):
    def run_workflow(self, existing=(), fail_stage=''):
        runner = Path(__file__).resolve().parents[1] / 'script/run_condor_job.sh'
        # Run the real orchestration with only the CMSSW operations replaced.
        source = runner.read_text()
        orchestration = source[source.index('echo "[INFO] label='):]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in existing:
                (root / name).touch()
            harness = '''
set -euo pipefail
GEN_SIM=gen_sim
GEN_SIM_RAW=gen_sim_raw
AODSIM=aod
MINIAODSIM=miniaod
EXONANOAODSIM=exo
CMSSW14=14 CMSSW15=15 CMSSW16=16
CFG_DIR=cfg EVENTS=2 SEED=42 SEED_STRIDE=1000
LABEL=test INPUT_NPY=Events_0.npy LXY=0 SAMPLE_TYPE=signal
MOTHER_PDG=999999 MU_MINUS_PDG=13 MU_PLUS_PDG=-13
activate_release() { :; }
valid_edm_file() { test -f "$1"; }
run_stage() {
  valid_edm_file "$2" && return 0
  if [ -n "$3" ]; then valid_edm_file "$3" || return 4; fi
  echo "$1" >> stages
  if [ "$1" = "$FAIL_STAGE" ]; then return 5; fi
  touch "$2"
}
'''
            result = subprocess.run(['bash', '-c', harness + orchestration], cwd=root,
                                    env={'PATH': '/usr/bin:/bin', 'FAIL_STAGE': fail_stage},
                                    text=True, capture_output=True)
            stages = (root / 'stages').read_text().splitlines() if (root / 'stages').exists() else []
            return result, stages

    def test_fresh_production_ends_with_exo_without_btv(self):
        result, stages = self.run_workflow()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(stages, ['gen_sim', 'digi_hlt', 'reco', 'miniaod', 'exonanoaod'])

    def test_exo_alone_marks_complete(self):
        result, stages = self.run_workflow(['exo'])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(stages, [])

    def test_resume_from_raw_and_aod(self):
        for existing, expected in ((['gen_sim_raw'], ['reco', 'miniaod', 'exonanoaod']),
                                   (['aod', 'miniaod'], ['exonanoaod']),
                                   (['miniaod'], ['gen_sim', 'digi_hlt', 'reco', 'exonanoaod'])):
            with self.subTest(existing=existing):
                result, stages = self.run_workflow(existing)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(stages, expected)

    def test_failed_exo_is_not_reported_complete(self):
        result, stages = self.run_workflow(['aod', 'miniaod'], fail_stage='exonanoaod')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(stages, ['exonanoaod'])
        self.assertNotIn('[DONE] EXONANOAODSIM:', result.stdout)


if __name__ == '__main__':
    unittest.main()
