// Developer-only oracle. Run only these fixed synthetic fixtures in the
// WebR virtual filesystem; no project path, archive or user input.
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const files = {
    'entry.R': 'dcef946f0844b605b863996e06663ac30ea5b7c636227016e685e4e282d85db5',
    'backup.R': '6882aff3a5ea662eddbbe338e3862ec7f3c6eccdff9c400e427bc5a88e6adc9a',
    'lib/billing.R': '3ed8bb4c981859e1a1cf473795b4f069a0b72a7bba26bfd9f6862a04eb89f983',
};
const baseUrl = path.resolve(process.argv[2]) + '/';
const {WebR} = require(baseUrl + 'webr.cjs');

async function run() {
    const r = new WebR({baseUrl, interactive: false});
    try {
        await r.init();
        await r.FS.mkdir('/home/web_user/lib');
        for (const [file, hash] of Object.entries(files)) {
            const data = fs.readFileSync(path.join(__dirname, '../tests/fixtures/r', file));
            if (crypto.createHash('sha256').update(data).digest('hex') !== hash)
                throw Error('unrecognized fixture: ' + file);
            await r.FS.writeFile('/home/web_user/' + file, data);
        }
        await r.evalRVoid(`
            setwd("/home/web_user")
            sys.source("entry.R", envir = globalenv())
            stopifnot(identical(environment(bill$tax), bill),
                      identical(environment(other$tax), other),
                      identical(value(), bill$tax), is.null(partial()),
                      identical(quoted(), quote(bill$total())))
        `);
        const probes = ['charge(2)', 'duplicate()', 'fallback()', 'hidden(other)', 'shadow()'];
        const result = {};
        for (const p of probes) result[p] = await r.evalRNumber(p);
        console.log(JSON.stringify({version: await r.evalRString('R.version.string'),
                                    files, result}, null, 2));
    } finally {
        r.close();
    }
}
run().catch(e => { console.error(e); process.exitCode = 1; });
