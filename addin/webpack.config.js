const path = require('path');
const webpack = require('webpack');
const HtmlWebpackPlugin = require('html-webpack-plugin');
const CopyPlugin = require('copy-webpack-plugin');

module.exports = async (env, argv) => {
  // Only load dev-certs when running webpack-dev-server (not during plain build).
  const isDevServer = !!process.argv.find((arg) => arg.includes('serve'));
  // Prod-Build = `webpack --mode production` (npm run build). Nur dann wird das
  // DEV-TEST-OVERRIDE-Inline-Script in taskpane.html NICHT ausgeliefert; die
  // Backend-Werte kommen dann ueber den DefinePlugin (BACKEND_URL/BACKEND_APP_ID).
  const isProd = argv.mode === 'production';
  let httpsOpts = {};
  if (isDevServer) {
    httpsOpts = await require('office-addin-dev-certs').getHttpsServerOptions();
  }

  const config = {
    entry: {
      taskpane: './src/taskpane.ts',
    },
    output: {
      path: path.resolve(__dirname, 'dist'),
      filename: '[name].js',
      clean: true,
    },
    resolve: {
      extensions: ['.ts', '.js'],
    },
    module: {
      rules: [
        {
          test: /\.ts$/,
          use: 'ts-loader',
          exclude: /node_modules/,
        },
      ],
    },
    plugins: [
      // Build-Zeit-Verdrahtung der Backend-Konfig (Werte bleiben Platzhalter bis WS-3).
      //   BACKEND_URL    -> konsumiert von src/backendConfig.ts (Default https://localhost:8000)
      //   BACKEND_APP_ID -> vorbereitet fuer authConfig.ts (graph-integrator); leer = Dev-Pfad
      // Token/Secrets werden hier NICHT eingebettet -- nur nicht-geheime IDs/URLs.
      new webpack.DefinePlugin({
        'process.env.BACKEND_URL': JSON.stringify(process.env.BACKEND_URL || ''),
        'process.env.BACKEND_APP_ID': JSON.stringify(process.env.BACKEND_APP_ID || ''),
      }),
      new HtmlWebpackPlugin({
        template: './src/taskpane.html',
        filename: 'taskpane.html',
        chunks: ['taskpane'],
        // isDev steuert das DEV-TEST-OVERRIDE im Template (EJS-Bedingung).
        // Prod-Build (mode production) -> false -> Override wird NICHT eingebettet.
        isDev: !isProd,
      }),
      new CopyPlugin({
        patterns: [
          { from: 'public', to: '.' },
          { from: 'assets', to: 'assets' },
          // Beide Manifeste mitliefern. manifest.xml wurde bisher NICHT kopiert;
          // beide werden vor webpack von scripts/build-manifest.cjs aus den
          // Templates generiert (ADDIN_HOST-Substitution).
          { from: 'manifest.json', to: 'manifest.json' },
          { from: 'manifest.xml', to: 'manifest.xml' },
        ],
      }),
    ],
    mode: 'development',
    devtool: 'source-map',
  };

  if (isDevServer) {
    config.devServer = {
      server: {
        type: 'https',
        options: {
          key: httpsOpts.key,
          cert: httpsOpts.cert,
          ca: httpsOpts.ca,
        },
      },
      port: 3000,
      hot: true,
      headers: {
        'Access-Control-Allow-Origin': '*',
        // Dev: Add-in-Assets NICHT cachen -- sonst zeigt die Outlook-WebView2
        // (New Outlook) nach Aenderungen die alte Task-Pane aus dem Wef-Cache.
        'Cache-Control': 'no-store',
      },
    };
  }

  return config;
};
