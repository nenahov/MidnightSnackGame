from setuptools import setup

setup(
	name='midnight_snack_game',
	version='0.2',
	description='Game for telegram',
	author='Vladimir Nenakhov',
	author_email='nenahov@gmail.com',
	packages=['domain'],
	python_requires='>=3.11,<3.16',
	install_requires=[
		'aiogram==3.34.0', 'pillow==13.0.0'
	],
)
