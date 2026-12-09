'use strict';
// Exercise read-only folder navigation, stale responses and layouts (#769).
const fs = require('node:fs');
const assert = require('node:assert/strict');
const {chromium} = require('playwright');
(async () => {
  const browser = await chromium.launch({headless:true, ...(process.env.BBUI_CHROMIUM ? {executablePath:process.env.BBUI_CHROMIUM} : {})});
  try {
    const page=await browser.newPage({viewport:{width:1600,height:1100}});
    const errors=[];page.on('pageerror',error=>errors.push(error.message));
    let html=fs.readFileSync('ui/index.html','utf8').replace(/<script\b[^>]*>[\s\S]*?<\/script>/gi,'');
    html=html.replace(/<link[^>]+href="\/([^\"]+)"[^>]*>/g,(_,path)=>path.endsWith('.css')?`<style>${fs.readFileSync(path,'utf8')}</style>`:'');
    html=html.replace('src="/ui/assets/app-icon.png"',`src="data:image/png;base64,${fs.readFileSync('ui/assets/app-icon.png').toString('base64')}"`);
    await page.setContent(html);
    await page.addStyleTag({content:'*,*::before,*::after{transition:none!important;animation:none!important}'});
    await page.evaluate(dicts=>{
      window.lang='de'; window.dicts=dicts;
      window.BBUI={core:{canBrowseArchives:()=>true},components:{i18n:{getLanguage:()=>lang,t:(key,params={})=>{
        const text=key.split('.').reduce((value,part)=>value?.[part],dicts[lang]);
        return typeof text==='string'?text.replace(/\{(\w+)\}/g,(_,key)=>params[key]??''):key;
      }}}};
      document.querySelectorAll('.page').forEach(el=>el.classList.toggle('active',el.id==='page-storage'));
      document.querySelectorAll('.nav-item').forEach(el=>el.classList.toggle('active',el.dataset.page==='storage'));
      document.documentElement.dataset.theme='light';
    },Object.fromEntries(['de','en'].map(lang=>[lang,JSON.parse(fs.readFileSync(`ui/i18n/${lang}.json`,'utf8'))])));
    for(const path of ['ui/js/utils/dom.js','ui/js/utils/format.js','ui/js/pages/dashboard.js','ui/js/pages/jobs.js','ui/js/pages/storage.js'])await page.addScriptTag({content:fs.readFileSync(path,'utf8')});
    await page.evaluate(()=>{
      const result={status:'success',finished_at:'2026-10-28T09:46:00Z',started_at:'2026-10-28T09:45:56Z',duration_seconds:4};
      window.baseRepo={last_info_refresh_at:'2026-10-28T11:48:00Z',repository_key:'flash',repository_name:'borg-backup-flash',display_name:'Flash',backup_type:'flash',storage_key:'local',storage_name:'Backup-Lokal',used_by:['job1','job2'],path_display:'/mnt/backup/borg-backup-flash',encryption:'repokey-blake2',borg_key_exported_at:'2026-10-24T15:40:00Z',borg_repository_id:'a'.repeat(64),repository_stats:{archives_count:14,total_size:43.4*1024**3,total_csize:42.2*1024**3,unique_csize:6.7*1024**3,latest_archive_files:123456,latest_archive_name:"flash-latest"},maintenance_results:{check:{...result,details:['Repository check complete. <safe>']},verify_data:result,prune:{...result,deleted_archives_count:2,deleted_archives:['old <archive>','older-archive']},compact:{...result,freed_space:'1.2 GB'}}};
      storageState.jobs=[{key:'job1',name:'Flash – Lokal',icon:'flash',icon_color:'blue',retention:{mode:'last',last:3}},{key:'job2',name:'Flash nachts',icon:'flash',icon_color:'blue',retention:{mode:'last',last:3}}];
      storageState.data={storages:[{storage_key:'local',display_name:'Backup-Lokal',location:'local'},{storage_key:'local2',display_name:'Zweites lokales Ziel',location:'local'},{storage_key:'usb',display_name:'USB-5TB',location:'usb',mount_state:'not_mounted'}],groups:{local:[baseRepo,{...baseRepo,repository_key:'old',display_name:'Archiv ohne Job',backup_type:'photos',borg_key_exported_at:'',used_by:[],storage_key:'local2',storage_name:'Zweites lokales Ziel',maintenance_results:{},repository_stats:{archives_count:0}}],usb:[{...baseRepo,repository_key:'usb',display_name:'Flash <USB>',storage_key:'usb',storage_name:'USB-5TB',used_by:[],repository_stats:{unique_csize:123,archives_count:4},maintenance_results:{}}]},repository_info_refresh:{enabled:false}};
      window.calls=[];
      window.fetch=async(url,options={})=>{
        calls.push({url,body:options.body});let data;
        if(url==='/api/repositories/lifecycle'){const key=JSON.parse(options.body).repository_key;data={allowed:key!=='flash',job_keys:key==='flash'?['job1','job2']:[],blockers:key==='flash'?['jobs_linked']:[],repository_id:'a'.repeat(64),archive_count:14};}
        else if(url.startsWith('/api/repositories/archives?'))data={repository_id:'a'.repeat(64),can_delete:true,archive_count:14,archives:Array.from({length:14},(_,i)=>({name:`flash-${String(i).padStart(2,'0')}`,id:`archive${i}`,start:'2026-10-28T09:00:00Z'}))};
        else if(url.startsWith('/api/repositories/archive-files?'))data={files:[{name:'boot',type:'d',path:'boot',mtime:'2026-10-28T09:00:00Z'}]};
        else if(url==='/api/repositories/info') {baseRepo.last_info_refresh_at='2026-10-30T14:17:00Z';baseRepo.repository_stats.latest_archive_files=123457;data={ok:true};}
        else if(url==='/api/storage')data=storageState.data;
        else if(url==='/api/jobs')data={jobs:storageState.jobs};
        else if(url==='/api/storage/check/state')data={running:false};
        else throw Error('Unexpected API '+url);
        return {ok:true,json:async()=>data};
      };
      document.getElementById('storage-location-list').addEventListener('click',onStorageLocationClick);
      document.getElementById('storage-content').addEventListener('click',onStorageContentClick);
      renderStorage(storageState.data);
    });
    await page.evaluate(()=>{
      document.getElementById('storage-content').addEventListener('submit',onStorageArchivePathSubmit);
      const original=fetch;
      window.pending=[]; window.delayPath=null; window.failFolder=true;
      window.fetch=async(url,options)=>{
        if(!url.startsWith('/api/repositories/archive-files?'))return original(url,options);
        const path=new URL(url,'http://fixture').searchParams.get('path');
        calls.push({url});
        if(path===delayPath)return new Promise(resolve=>pending.push(resolve));
        if(path==='broken'&&failFolder)return {ok:false,status:500,json:async()=>({error:'Unavailable'})};
        const dirs={
          '':[{type:'d',name:'folder',path:'folder'},{type:'d',name:'empty',path:'empty'},{type:'d',name:'broken',path:'broken'}],
          folder:[{type:'d',name:'nested',path:'folder/nested'},{type:'-',name:'<safe>.txt',path:'folder/<safe>.txt',size:4}],
          'folder/nested':[{type:'-',name:'hello.txt',path:'folder/nested/hello.txt',size:2}],empty:[],broken:[]
        };
        return {ok:true,json:async()=>({files:dirs[path]||[]})};
      };
    });
    const card=page.locator('[data-repository-card=flash]');
    const capture=async name=>{
      if(process.env.BBUI_SCREENSHOT_DIR){fs.mkdirSync(process.env.BBUI_SCREENSHOT_DIR,{recursive:true});await card.screenshot({path:`${process.env.BBUI_SCREENSHOT_DIR}/${name}.png`});}
    };
    await card.locator('[data-storage-action=toggle-repository]').click();
    for(const lang of ['de','en'])for(const theme of ['light','dark']){
      await page.evaluate(({lang,theme})=>{window.lang=lang;document.documentElement.dataset.theme=theme;renderStorage(storageState.data);},{lang,theme});
      assert.equal(await card.locator('.storage-overview-section').count(),3);
      assert.equal(await card.locator('.storage-overview-details .storage-repository-detail-item').count(),3);
      await capture(`overview-${lang}-${theme}`);
    }
    await page.evaluate(()=>{window.lang='de';document.documentElement.dataset.theme='light';renderStorage(storageState.data);});
    await page.evaluate(()=>{BBUI.core.canBrowseArchives=()=>false;});
    await card.locator('[data-repository-tab=archives]').click();
    await page.waitForFunction(()=>BBUI.storageState.archiveCache.flash?.data);
    const list=card.locator('.storage-archive-layout.is-read-only');
    assert.match(await list.innerText(),/flash-00/);
    assert.match(await card.locator('.storage-archive-intro').innerText(),/Operator/);
    assert.equal(await list.locator('.storage-archive-entry button, .storage-archive-browser').count(),0);
    await list.locator('.storage-archive-row').first().click();
    await page.evaluate(()=>loadRepositoryArchiveFiles('flash','flash-00'));
    assert.equal(await page.evaluate(()=>calls.filter(c=>c.url?.includes('archive-files')).length),0);
    await page.evaluate(()=>{BBUI.core.canBrowseArchives=()=>true;renderStorage(storageState.data);});
    await card.locator('[data-storage-action=open-repository-archive]').first().click();
    await page.waitForFunction(()=>!BBUI.storageState.archiveBrowser.loading);
    const tree=card.locator('.storage-archive-tree');
    const toggle=path=>tree.locator(`[data-storage-action=archive-tree-toggle][data-path="${path}"]`);
    const select=path=>tree.locator(`[data-storage-action=browse-repository-archive-path][data-path="${path}"]`);
    await toggle('folder').click();
    await select('folder/nested').waitFor();
    assert.equal(await page.evaluate(()=>BBUI.storageState.archiveBrowser.path),'','Expand does not navigate');
    assert.equal(await toggle('folder').getAttribute('aria-expanded'),'true');
    assert.equal(await page.evaluate(()=>document.activeElement.dataset.path),'folder','Toggle focus survives asynchronous render');
    await toggle('folder').click();
    assert.equal(await select('folder/nested').count(),0);
    await toggle('folder').click();
    await select('folder/nested').click();
    await page.waitForFunction(()=>BBUI.storageState.archiveBrowser.files[0]?.name==='hello.txt');
    assert.equal(await select('folder/nested').getAttribute('aria-current'),'location');
    await card.locator('.storage-archive-path-details summary').click();
    await card.locator('#storage-archive-path').fill('/folder/');
    await card.locator('#storage-archive-path').press('Enter');
    await page.waitForFunction(()=>BBUI.storageState.archiveBrowser.files.length===2);
    assert.match(await card.locator('.storage-archive-content').innerText(),/<safe>.txt/);
    assert.equal(await card.locator('.storage-archive-content safe').count(),0,'Archive names escaped');
    await select('empty').click();
    await page.waitForFunction(()=>BBUI.storageState.archiveBrowser.path==='empty'&&!BBUI.storageState.archiveBrowser.loading);
    assert.equal(await page.evaluate(()=>BBUI.storageState.archiveBrowser.files.length),0);
    await toggle('broken').click();
    await tree.locator('[data-storage-action=archive-tree-retry]').waitFor();
    await page.evaluate(()=>{failFolder=false;});
    await tree.locator('[data-storage-action=archive-tree-retry]').click();
    await page.waitForFunction(()=>!BBUI.storageState.archiveBrowser.nodes.get('broken').error);
    // Concurrent folder requests must not overwrite a newer navigation, including A/B/A.
    await page.evaluate(()=>{delayPath='folder';window.first=loadRepositoryArchiveFiles('flash','flash-00','folder');});
    await page.evaluate(()=>loadRepositoryArchiveFiles('flash','flash-00','empty'));
    await page.evaluate(()=>{window.last=loadRepositoryArchiveFiles('flash','flash-00','folder');});
    assert.equal(await page.evaluate(()=>pending.length),1,'Shared in-flight read');
    await page.evaluate(async()=>{pending.shift()({ok:true,json:async()=>({files:[{type:'-',name:'latest.txt',path:'folder/latest.txt'}]})});await Promise.all([first,last]);delayPath=null;});
    assert.match(await card.locator('.storage-archive-content').innerText(),/latest.txt/);
    // Closing/reopening the exact same archive invalidates the old session.
    await page.evaluate(()=>{delayPath='empty';window.old=loadRepositoryArchiveFiles('flash','flash-00','empty');});
    await card.locator('[data-storage-action=close-repository-archive]').click();
    await card.locator('[data-storage-action=open-repository-archive]').first().click();
    await page.waitForFunction(()=>!BBUI.storageState.archiveBrowser.loading);
    await page.evaluate(async()=>{pending.shift()({ok:true,json:async()=>({files:[{type:'-',name:'stale.txt'}]})});await old;delayPath=null;});
    assert.doesNotMatch(await card.locator('.storage-archive-content').innerText(),/stale.txt/);
    await select('folder').click();
    await page.waitForFunction(()=>!BBUI.storageState.archiveBrowser.loading);
    await card.locator('[data-storage-action=toggle-archive-list]').click();
    assert.equal(await card.locator('.storage-archive-column').isVisible(),false);
    assert.equal(await card.locator('[data-storage-action=toggle-archive-list]').getAttribute('aria-expanded'),'false');
    await card.locator('[data-storage-action=toggle-archive-list]').click();
    assert.equal(await card.locator('.storage-archive-column').isVisible(),true);
    for(const width of [1600,1024,390])for(const theme of ['light','dark']){
      await page.setViewportSize({width,height:1100});
      await page.evaluate(theme=>{document.documentElement.dataset.theme=theme;},theme);
      await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,`No horizontal overflow ${width}`);
      assert.ok((await card.locator('.storage-archive-content').boundingBox()).height>80);
      await capture(`explorer-${width}-${theme}`);
    }
    assert.deepEqual(errors,[]);
    console.log('Repository navigation passed: tree, path input, retry, races, layouts and themes');
  } finally { await browser.close(); }
})().catch(error=>{console.error(error);process.exit(1);});
