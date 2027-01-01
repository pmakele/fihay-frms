const assert=require('node:assert/strict');
const {allowedRecordPath,credentialFields,sanitizeRecord}=require('../static/offline.js');
const origin='https://farm.example.invalid';
for(const path of ['/livestock','/livestock/1/animals','/expenses','/crops/42/updates','/inventory/2/transactions/3/edit']){
  assert.ok(allowedRecordPath(path,origin),path);
}
for(const path of ['/login','/logout','/register','/forgot-password','/reset-password','/account/password','/admin/users','/switch-farm','/sales?unexpected=true','https://other.invalid/expenses','//other.invalid/expenses','/help']){
  assert.ok(!allowedRecordPath(path,origin),path);
}
assert.ok(credentialFields({password:'test'}));
assert.ok(credentialFields({temporary_password:'test'}));
assert.ok(credentialFields({token:'test'}));
assert.ok(!credentialFields({_csrf:'test',description:'field activity'}));
assert.deepEqual(sanitizeRecord({_csrf:'test',description:'field activity'}),{description:'field activity'});
console.log('PASS: offline path allowlist, account and credential exclusion, CSRF token removal.');
