import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { test } from 'node:test';

const [renovateRoot, presetPath] = process.argv.slice(2);
const { init } = await import(pathToFileURL(resolve(renovateRoot, 'dist/logger/index.js')));
await init();
const { applyPackageRules } = await import(pathToFileURL(resolve(renovateRoot, 'dist/util/package-rules/index.js')));
const { filterVersions } = await import(pathToFileURL(resolve(renovateRoot, 'dist/workers/repository/process/lookup/filter.js')));
const { get: getVersioning } = await import(pathToFileURL(resolve(renovateRoot, 'dist/modules/versioning/index.js')));
const preset = JSON.parse(await readFile(presetPath, 'utf8'));

function apply(dependency, localRules = []) {
  return applyPackageRules({
    datasource: 'npm',
    manager: 'npm',
    ...dependency,
    packageRules: [...preset.packageRules, ...localRules],
  });
}

test('lock file maintenance delegates inherited release age to package managers', async () => {
  const result = await apply({ updateType: 'lockFileMaintenance', minimumReleaseAge: '3 days' });
  assert.equal(result.minimumReleaseAge, null);
  assert.equal(preset.lockFileMaintenance.enabled, true);
});

for (const updateType of ['major', 'minor', 'patch', 'pin', 'digest', 'pinDigest', 'lockfileUpdate', 'rollback', 'bump', 'replacement']) {
  test(`${updateType} updates retain the consumer release-age policy`, async () => {
    const result = await apply({ packageName: 'unrelated-package', updateType, minimumReleaseAge: '3 days' });
    assert.equal(result.minimumReleaseAge, '3 days');
  });
}

test('consumer manager rules can disable unsupported maintenance without disabling other managers', async () => {
  const localRules = [{
    matchManagers: ['composer'],
    matchUpdateTypes: ['lockFileMaintenance'],
    enabled: false,
  }];
  const unsupported = await apply({ manager: 'composer', updateType: 'lockFileMaintenance' }, localRules);
  assert.equal(unsupported.enabled, false);
  const supported = await apply({ manager: 'npm', updateType: 'lockFileMaintenance' }, localRules);
  assert.notEqual(supported.enabled, false);
  const ordinary = await apply({ manager: 'composer', updateType: 'patch' }, localRules);
  assert.notEqual(ordinary.enabled, false);
});

for (const updateType of ['minor', 'patch']) {
  test(`${updateType} updates retain the routine group`, async () => {
    const result = await apply({ packageName: 'unrelated-package', updateType });
    assert.equal(result.groupName, 'non-major dependencies');
  });
}

test('unrelated majors do not enter the routine group', async () => {
  const result = await apply({ packageName: 'unrelated-package', updateType: 'major' });
  assert.equal(result.groupName, undefined);
});

test('the SDK hold leaves .NET 10 patches, .NET 12 and non-SDK packages eligible', async () => {
  const versions = ['10.0.405', '11.0.100-rc.2', '11.0.101', '12.0.100'];
  const releases = versions.map(version => ({ version }));
  const sdkVersions = ['10.0.405', '12.0.100'];
  for (const [manager, datasource, packageName, expected] of [
    ['github-actions', 'dotnet-version', 'dotnet-sdk', sdkVersions],
    ['custom.regex', 'dotnet-version', 'dotnet-sdk', sdkVersions],
    ['github-actions', 'dotnet-version', 'dotnet-runtime', versions],
    ['nuget', 'nuget', 'Microsoft.Extensions.DependencyInjection', versions],
    ['npm', 'npm', 'dotnet-sdk', versions],
  ]) {
    const config = await apply({ manager, datasource, packageName });
    const versioning = getVersioning(datasource === 'nuget' ? 'nuget' : 'semver-coerced');
    const candidates = filterVersions(config, '10.0.404', '12.0.100', releases, versioning);
    assert.deepEqual(candidates.map(({ version }) => version), expected, packageName);
  }
});

for (const packageName of ['@sveltejs/kit', '@sveltejs/adapter-cloudflare', '@sveltejs/adapter-static']) {
  for (const updateType of ['major', 'minor', 'patch']) {
    test(`${packageName} ${updateType} updates use the upstream release group`, async () => {
      const result = await apply({ packageName, updateType, sourceUrl: 'https://github.com/sveltejs/kit' });
      assert.equal(result.groupName, 'SvelteKit');
    });
  }
}

test('consumer compatibility groups override both shared groups', async () => {
  const localRules = [{
    matchPackageNames: ['@sveltejs/kit', 'vite'],
    groupName: 'SvelteKit and Vite',
  }];
  for (const packageName of ['@sveltejs/kit', 'vite']) {
    const result = await apply({
      packageName,
      updateType: 'minor',
      sourceUrl: packageName === 'vite' ? 'https://github.com/vitejs/vite' : 'https://github.com/sveltejs/kit',
    }, localRules);
    assert.equal(result.groupName, 'SvelteKit and Vite');
  }
  const unrelated = await apply({ packageName: 'unrelated-package', updateType: 'patch' }, localRules);
  assert.equal(unrelated.groupName, 'non-major dependencies');
});

test('ordinary updates wait three days by default', () => {
  assert.equal(preset.minimumReleaseAge, '3 days');
  assert.equal(preset.automerge, false);
});

for (const updateType of ['minor', 'patch', 'digest', 'pinDigest', 'lockFileMaintenance']) {
  test(`${updateType} updates merge themselves with the routine label`, async () => {
    const result = await apply({ packageName: 'unrelated-package', updateType });
    assert.equal(result.automerge, true);
    assert.deepEqual(result.addLabels, ['routine']);
  });
}

for (const [datasource, currentValue, newMajor] of [['npm', '^4.11.1', 4], ['npm', '~1.2.0', 1], ['nuget', '10.0.14', 10], ['pypi', '>=0.16.0', 0]]) {
  test(`a ${datasource} pin of ${currentValue} within major ${newMajor} merges itself with the routine label`, async () => {
    const result = await apply({ datasource, packageName: 'unrelated-package', updateType: 'pin', isPin: true, currentValue, newMajor });
    assert.equal(result.automerge, true);
    assert.deepEqual(result.addLabels, ['routine']);
  });
}

for (const [datasource, currentValue, newMajor] of [['nuget', '10.0.14', 11], ['nuget', '2.0.14', 3], ['pypi', '>=0.16.0', 1], ['npm', '>=1.0.0', 3], ['npm', '*', 3]]) {
  test(`a ${datasource} pin of ${currentValue} to major ${newMajor} waits for review without the routine label`, async () => {
    const result = await apply({ datasource, packageName: 'unrelated-package', updateType: 'pin', isPin: true, currentValue, newMajor });
    assert.notEqual(result.automerge, true);
    assert.equal(result.addLabels, undefined);
  });
}

for (const [datasource, packageName] of [['npm', 'prettier'], ['npm', 'prettier-plugin-svelte'], ['npm', '@ianvs/prettier-plugin-sort-imports'], ['npm', '@biomejs/biome'], ['nuget', 'csharpier'], ['pypi', 'ruff']]) {
  for (const updateType of ['minor', 'patch']) {
    test(`${packageName} ${updateType} updates are pinned in the formatters group and stay routine`, async () => {
      const result = await apply({ datasource, packageName, updateType });
      assert.equal(result.groupName, 'formatters');
      assert.equal(result.rangeStrategy, 'pin');
      assert.equal(result.automerge, true);
      assert.deepEqual(result.addLabels, ['routine']);
    });
  }
}

test('packages that only resemble formatters stay in the routine group', async () => {
  for (const packageName of ['eslint-config-prettier', 'eslint-plugin-prettier', 'ruff-lsp']) {
    const result = await apply({ packageName, updateType: 'patch' });
    assert.equal(result.groupName, 'non-major dependencies');
    assert.equal(result.rangeStrategy, undefined);
  }
});

test('consumer groups override the formatters group', async () => {
  const localRules = [{ matchPackageNames: ['@biomejs/**'], groupName: 'biome' }];
  const result = await apply({ packageName: '@biomejs/biome', updateType: 'minor' }, localRules);
  assert.equal(result.groupName, 'biome');
});

test('majors still wait for review without the routine label', async () => {
  const result = await apply({ packageName: 'unrelated-package', updateType: 'major' });
  assert.notEqual(result.automerge, true);
  assert.equal(result.addLabels, undefined);
});

test('a consumer rule can keep its updates review-only and keeps the routine label', async () => {
  const localRules = [{ matchUpdateTypes: ['minor', 'patch', 'digest', 'pin', 'pinDigest', 'lockFileMaintenance'], automerge: false }];
  const result = await apply({ packageName: 'unrelated-package', updateType: 'digest' }, localRules);
  assert.equal(result.automerge, false);
  assert.deepEqual(result.addLabels, ['routine']);
});

test('consumer labels add to the routine label', async () => {
  const localRules = [{ matchManagers: ['npm'], addLabels: ['javascript'] }];
  const result = await apply({ packageName: 'unrelated-package', updateType: 'patch' }, localRules);
  assert.deepEqual(result.addLabels, ['routine', 'javascript']);
});
