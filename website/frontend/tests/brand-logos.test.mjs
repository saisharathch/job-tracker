import test from 'node:test';
import assert from 'node:assert/strict';
import {brandDomain,brandLogoSources,brandInitials} from '../src/brand-logos.ts';

test('CVS Health and Braze use the correct public employer domains',()=>{
 for(const name of ['CVS Health',' CVS HEALTH ','CVS Health Corporation','CVS']){
  assert.equal(brandDomain(name),'cvshealth.com');
 }
 for(const name of ['Braze','BRAZE','Braze, Inc.'])assert.equal(brandDomain(name),'braze.com');
});
test('logo lookup handles punctuation and aliases, never probes arbitrary companies',()=>{
 assert.equal(brandDomain("Lowe’s"),'lowes.com');
 assert.equal(brandDomain('Hims & Hers'),'hims.com');
 assert.equal(brandDomain('The Home Depot'),'homedepot.com');
 for(const name of ['https://example.com/job/private','Unknown employer','__proto__','constructor']){
  assert.deepEqual(brandLogoSources(name),[]);
 }
 assert.equal(brandInitials('Unknown employer'),'UN');
});
test('two fixed providers receive only the mapped public domain',()=>{
 const urls=brandLogoSources('Braze');
 assert.equal(urls.length,2);
 assert.equal(new URL(urls[0]).searchParams.get('domain'),'braze.com');
 assert.equal(new URL(urls[1]).pathname,'/ip3/braze.com.ico');
 assert.notEqual(new URL(urls[0]).host,new URL(urls[1]).host);
});
