/** @file Runs the offline gallery through Chromium on desktop and mobile, including the clipboard refusal path. */
const { chromium } = require('playwright-core');
const { pathToFileURL } = require('node:url');
const path = require('node:path');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const testFolder = path.join(__dirname,'pruebas');
fs.mkdirSync(testFolder,{recursive:true});
const root=process.env.CATALOGUE_ROOT || path.resolve(__dirname,'..','..');
const file = pathToFileURL(path.join(root,'muestrario.html')).href;
const playlist = JSON.parse(fs.readFileSync(path.join(root,'escenas','tomas.json'),'utf8'));
const tracks=JSON.parse(fs.readFileSync(path.join(root,'sonidos','gestos.json'),'utf8'));
const executablePath=process.env.CHROME_BIN || chromium.executablePath();
(async function checkGallery() {
    const browser=await chromium.launch({headless:true,executablePath});
    try {
        for (const [width,theme,motion] of [[1280,'dark','no-preference'],[375,'light','reduce'],[320,'dark','reduce'],[780,'light','no-preference'],[1280,'light','reduce'],[375,'dark','no-preference']]) {
            const context=await browser.newContext({viewport:{width,height:850},colorScheme:theme,reducedMotion:motion,
                permissions:theme==='dark'?['clipboard-read','clipboard-write']:[]});
            const page=await context.newPage();
            const errors=[];
            page.on('pageerror',error=>errors.push(error.message));
            const requests=[];
            page.on('request',request=>{if(request.url().startsWith('http'))requests.push(request.url());});
            await page.goto(file);
            await page.evaluate(async()=>{await document.fonts.ready;await Promise.all([...document.images].map(async img=>{img.loading='eager';await img.decode()}))});
            const label=width+'-'+theme;
            await page.screenshot({path:path.join(testFolder,label+'.jpg'),quality:87});
            assert.equal(await page.locator('img').count(),27);
            assert.equal(await page.locator('input').count(),28);
            assert.ok(await page.locator('#copy').isEnabled());
            assert.deepEqual(await page.locator('input:checked').evaluateAll(inputs => inputs.map(input=>input.value)),['B3','W1','I1','F1','T1','T3','T4','Q1','R2','L2','A2','H2','P1','E2']);
            assert.equal(await page.locator('output').textContent(),'14 elegidos');
            const overflow=await page.evaluate(()=>document.documentElement.scrollWidth-document.documentElement.clientWidth);
            assert.equal(overflow,0,'ancho '+width);
            const clip=page.locator('header video');
            const flight=page.locator('#escenas video');
            await flight.evaluate(async video=>{video.muted=true;await video.play();video.pause();video.currentTime=1.9});
            assert.equal(await flight.evaluate(video=>video.duration),3);
            await clip.evaluate(async video=>{await video.play();video.pause();video.currentTime=2.4});
            assert.equal(await clip.evaluate(video=>video.duration),4);
            await page.keyboard.press('Tab');
            assert.equal(await page.evaluate(()=>document.activeElement.value),'B3');
            await page.evaluate(()=>{for(const input of document.querySelectorAll('input:checked')) input.click()});
            assert.ok(await page.locator('#copy').isDisabled());
            await page.locator('input[value=B3]').focus();
            await page.keyboard.press('Space');
            await page.locator('label:has(input[value=W3]) img').click();
            await page.locator('label:has(input[value=I3]) img').click();
            await page.locator('label:has(input[value=F1]) img').click();
            await page.locator('input[value=F1]').press('Space');
            assert.equal(await page.locator('output').textContent(),'3 elegidos');
            const last=page.locator('input[value=E2]');
            await last.check();
            const bottom=await last.boundingBox();
            const top=await page.locator('footer').boundingBox();
            assert.ok(bottom.y+bottom.height<top.y,'opciones tapadas '+JSON.stringify({bottom,top}));
            await page.locator('#copy').click();
            await page.waitForFunction(()=>document.querySelector('#notice').innerText!== 'Copiando…');
            const manual=await page.locator('#choice').isVisible();
            const text=manual?await page.locator('#choice').inputValue():await page.evaluate(()=>navigator.clipboard.readText());
            assert.ok(text.includes('B3 con')&&text.includes('W3')&&text.includes('I3')&&!text.includes('F1')&&text.includes('E2'));
            await last.uncheck();
            assert.ok(await page.locator('#choice').isHidden());
            assert.equal(await page.locator('#notice').innerText(),'');
            await page.locator('a[href="#escenas"]').click();
            await page.locator('#scene').focus();
            assert.equal(await page.locator('#scene option').count(),playlist.length);
            const initialBox=await flight.boundingBox();
            assert.ok(Math.abs(initialBox.width / initialBox.height - 9/16) < .005);
            const footer=await page.locator('footer').boundingBox();
            assert.ok(initialBox.y+initialBox.height<=footer.y,'Controles tapados '+JSON.stringify({initialBox,footer}));
            const [modelDownload]=await Promise.all([page.waitForEvent('download',{timeout:5000}),page.locator('#scene-source').click()]);
            assert.equal(modelDownload.suggestedFilename(),'envio.blend');
            assert.deepEqual(fs.readFileSync(await modelDownload.path()),fs.readFileSync(path.join(root,playlist[0].model)));
            assert.ok(await page.locator('#timing').innerText().then(text=>text.includes('Con sonido')));
            for(const [link,format,asset] of [['#scene-movie','mp4',playlist[0].preview],
                                             ['#scene-sound','wav',tracks.envio.pista.archivo]]) {
                const [downloaded]=await Promise.all([
                    page.waitForEvent('download',{timeout:6500}),page.locator(link).click({timeout:3000})
                ]);
                assert.equal(downloaded.suggestedFilename(),'envio.'+format);
                assert.deepEqual(fs.readFileSync(await downloaded.path()),fs.readFileSync(path.join(root,asset)));
            }
            await page.screenshot({path:path.join(testFolder,label+'-escenas.jpg'),quality:87});
            for (const take of playlist) {
                await page.locator('#scene').selectOption(take.id);
                assert.equal(await page.locator('#description').innerText(),take.description);
                assert.equal(await page.locator('#scene-source').getAttribute('href'),take.model);
                assert.ok(fs.statSync(path.join(root,take.model)).size>1024);
                const track=page.locator('#scene-sound');
                assert.ok(await page.locator('#scene-movie').evaluate(link=>link.href===document.getElementById('demo').src));
                assert.equal(await page.locator('#scene-movie').getAttribute('download'),take.id+'.mp4');
                assert.equal(await track.isVisible(),take.audio);
                assert.equal(await track.evaluate(link=>link.href.startsWith('data:audio/wav;base64,')),take.audio);
                if (!take.audio) assert.equal(await track.getAttribute('href'),null);
                if (width===1280 && theme==='dark') {
                    for(const [link,asset] of [['#scene-movie',take.preview],...(take.audio?[['#scene-sound',tracks[take.id].pista.archivo]]:[])]) {
                        const [saved]=await Promise.all([page.waitForEvent('download',{timeout:6500}),page.locator(link).click({timeout:3000})]);
                        assert.deepEqual(fs.readFileSync(await saved.path()),fs.readFileSync(path.join(root,asset)));
                    }
                }
                assert.equal(await track.getAttribute('download'),take.audio?take.id+'.wav':null);
                assert.equal(await page.locator('#scene-source').isVisible(),true);
                const dimensions=await flight.evaluate(async video=>{
                    if (!video.paused) throw new Error('Reproducción espontánea');
                    video.muted=true;
                    await video.play();
                    video.pause();
                    return [video.videoWidth,video.videoHeight,video.duration];
                });
                assert.equal(dimensions[0]*16,dimensions[1]*9);
                assert.ok(Math.abs(dimensions[2]-take.frames/take.fps)<.025);
                assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth-document.documentElement.clientWidth),0);
            }
            await page.locator('#scene').press('Home');
            assert.equal(await page.locator('#scene').inputValue(),'envio');
            await page.locator('a[href="#redes"]').click();
            await page.screenshot({path:path.join(testFolder,label+'-redes.jpg'),quality:85});
            if(motion==='reduce') assert.equal(await page.evaluate(()=>document.getAnimations().length),0);
            if(width===375||width===1280){
                await page.addScriptTag({path:require.resolve('axe-core/axe.min.js')});
                const violations=await page.evaluate(async()=> (await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}})).violations
                    .map(item=>({id:item.id,node:item.nodes[0].target,why:item.nodes[0].failureSummary})));
                assert.deepEqual(violations,[]);
                await page.addStyleTag({content:'html{filter:grayscale(100%)}'});
                await page.screenshot({path:path.join(testFolder,label+'-gris.jpg'),quality:83});
            }
            assert.deepEqual(errors,[]);
            assert.deepEqual(requests,[]);
            console.log(label,manual?'manual':'portapapeles','revisión completa');
            await context.close();
        }
    } finally { await browser.close(); }
})().catch(error=>{console.error(error);process.exitCode=1;});
