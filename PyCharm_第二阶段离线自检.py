"""从PyCharm右键运行，检查本地三个裤装词库及生成/审核/回填测试。"""
import os
import sys
from pathlib import Path
import unittest
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
os.chdir(root)
from app import RELEASE_VERSION
print('项目位置:',root)
print('程序版本:',RELEASE_VERSION)
if RELEASE_VERSION != 'v0.10.12':
    raise RuntimeError('项目版本不符：请确认打开的是v0.10.12目录')
suite=unittest.defaultTestLoader.discover(str(root/'tests'),pattern='test_v101_phase2_winter_integration.py',top_level_dir=str(root/'tests'))
result=unittest.TextTestRunner(verbosity=2).run(suite)
if not result.wasSuccessful():
    raise SystemExit(1)
print('新裤装第二阶段离线专项测试通过；注意本测试不调用真实视觉API。')
