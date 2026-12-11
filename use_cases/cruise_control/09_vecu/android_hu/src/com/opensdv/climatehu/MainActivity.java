package com.opensdv.climatehu;

import android.app.Activity;
import android.graphics.Color;
import android.net.wifi.WifiManager;
import android.os.Bundle;
import android.os.Handler;
import android.view.View;
import android.widget.Button;
import android.widget.TextView;
import java.io.IOException;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.MulticastSocket;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;

public class MainActivity extends Activity {

    /* SOME/IP HU Climate service 0x0007 */
    private static final String  MCAST_ADDR  = "239.0.0.1";
    private static final int     MCAST_PORT  = 30504;
    private static final int     SVC_ID      = 0x0007;
    private static final int     EV_TEMP     = 0x8010;
    private static final int     EV_AC       = 0x8011;
    private static final int     EV_FAN      = 0x8012;
    /* Cruise control HMI: this app sends EV_CC_CMD (CC_HMI_Command value) per button press and
     * displays the state/set speed the hub publishes back (the hub owns the cruise state). */
    private static final int     EV_CC_CMD   = 0x8013;
    private static final int     EV_CC_SPD   = 0x8014;
    private static final int     EV_CC_STATE = 0x8015;

    private int mTemp = 22;   /* °C */
    private int mAcOn = 0;    /* 0=off */
    private int mFan  = 0;    /* 0-5 */
    private int mSession = 1;
    private int mCcState = 0;   /* 0=off, 1=active */
    private int mCcSet   = 0;   /* km/h */

    private TextView tvTemp, tvFan, tvStatus, tvCc;
    private Button   btnAC;
    private WifiManager.MulticastLock mMcastLock;
    private Handler mHandler = new Handler();
    private DatagramSocket mSocket;
    /* Optional unicast copy of every event (SIL: emulator NAT cannot deliver multicast to the
     * host). Set with: am start -n .../.MainActivity --es sink 10.0.2.2   (10.0.2.2 = emulator host).
     * Absent on the HIL board, so HIL behaviour is unchanged. */
    private String mSink = null;
    private int    mSinkPort = MCAST_PORT;
    /* Receive side: the climate state is shared with the HIL/SIL panel, so events sent by the
     * simulation side (SOME/IP notifications on the same group/port) update this UI too. */
    private MulticastSocket mRx;
    private volatile boolean mRunning = true;

    private static final String[] FAN_ICONS = {"○○○○○", "▲○○○○", "▲▲○○○", "▲▲▲○○", "▲▲▲▲○", "▲▲▲▲▲"};

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_main);
        String sink = getIntent().getStringExtra("sink");   /* "host" or "host:port" */
        /* Persist the sink so a normal (launcher) start keeps feeding the hub. */
        android.content.SharedPreferences prefs = getSharedPreferences("hu", MODE_PRIVATE);
        if (sink != null) prefs.edit().putString("sink", sink).apply();
        else sink = prefs.getString("sink", null);
        if (sink != null) {
            int c = sink.lastIndexOf(':');
            if (c > 0) { mSink = sink.substring(0, c); mSinkPort = Integer.parseInt(sink.substring(c + 1)); }
            else       { mSink = sink; }
        }

        tvTemp   = (TextView) findViewById(R.id.tvTemp);
        tvFan    = (TextView) findViewById(R.id.tvFan);
        tvStatus = (TextView) findViewById(R.id.tvStatus);
        btnAC    = (Button)   findViewById(R.id.btnAC);
        tvCc     = (TextView) findViewById(R.id.tvCc);

        /* Acquire multicast lock (Android blocks multicast without this) */
        WifiManager wm = (WifiManager) getApplicationContext()
                .getSystemService(WIFI_SERVICE);
        mMcastLock = wm.createMulticastLock("climate_hu");
        mMcastLock.acquire();

        /* Open UDP socket once */
        new Thread(new Runnable() {
            public void run() {
                try { mSocket = new DatagramSocket(); }
                catch (IOException e) { updateStatus("Socket error: " + e.getMessage()); }
            }
        }).start();

        startReceiver();
        updateDisplay();

        /* Buttons */
        findViewById(R.id.btnTempDown).setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                if (mTemp > 16) { mTemp--; updateDisplay(); send(EV_TEMP, (byte) mTemp); }
            }
        });
        findViewById(R.id.btnTempUp).setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                if (mTemp < 30) { mTemp++; updateDisplay(); send(EV_TEMP, (byte) mTemp); }
            }
        });
        btnAC.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                mAcOn = 1 - mAcOn; updateDisplay(); send(EV_AC, (byte) mAcOn);
            }
        });
        findViewById(R.id.btnFanDown).setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                if (mFan > 0) { mFan--; updateDisplay(); send(EV_FAN, (byte) mFan); }
            }
        });
        findViewById(R.id.btnFanUp).setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                if (mFan < 5) { mFan++; updateDisplay(); send(EV_FAN, (byte) mFan); }
            }
        });

        /* Cruise control: one command per press (SET=1 RESUME=2 CANCEL=3 ACCEL=4 DECEL=5, = CC_HMI_Command).
         * Not part of the keepalive: a repeated command would be a second press. */
        bindCc(R.id.btnCcSet, 1);
        bindCc(R.id.btnCcResume, 2);
        bindCc(R.id.btnCcCancel, 3);
        bindCc(R.id.btnCcAccel, 4);
        bindCc(R.id.btnCcDecel, 5);
        updateCc();

        /* Periodic keepalive — resend current state every 5s */
        mHandler.postDelayed(mKeepalive, 5000);
    }

    private void bindCc(int id, final int cmd) {
        findViewById(id).setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) { send(EV_CC_CMD, (byte) cmd); }
        });
    }

    private void updateCc() {
        if (mCcState == 1) {
            tvCc.setText("CRUISE  " + mCcSet + " km/h");
            tvCc.setTextColor(Color.parseColor("#4CD964"));
        } else {
            tvCc.setText(mCcSet >= 30 ? "CRUISE  OFF  (RES " + mCcSet + ")" : "CRUISE  OFF");
            tvCc.setTextColor(Color.parseColor("#888888"));
        }
    }

    private Runnable mKeepalive = new Runnable() {
        public void run() {
            send(EV_TEMP, (byte) mTemp);
            send(EV_AC,   (byte) mAcOn);
            send(EV_FAN,  (byte) mFan);
            mHandler.postDelayed(this, 5000);
        }
    };

    /* Receive climate events from the network (panel / other head units). */
    private void startReceiver() {
        new Thread(new Runnable() {
            public void run() {
                try {
                    MulticastSocket ms = new MulticastSocket(null);
                    ms.setReuseAddress(true);
                    ms.bind(new InetSocketAddress(MCAST_PORT));
                    try { ms.joinGroup(InetAddress.getByName(MCAST_ADDR)); }
                    catch (IOException e) { /* no multicast route: unicast still works */ }
                    mRx = ms;
                    byte[] buf = new byte[64];
                    while (mRunning) {
                        DatagramPacket p = new DatagramPacket(buf, buf.length);
                        ms.receive(p);
                        DatagramSocket tx = mSocket;
                        if (tx != null && p.getPort() == tx.getLocalPort()) continue;   /* our own event */
                        applyRemote(p.getData(), p.getLength());
                    }
                } catch (IOException e) {
                    if (mRunning) updateStatus("RX error: " + e.getMessage());
                }
            }
        }).start();
    }

    private void applyRemote(byte[] d, int n) {
        if (n < 17 || d[14] != 0x02) return;                       /* NOTIFICATION with payload */
        int svc = ((d[0] & 0xFF) << 8) | (d[1] & 0xFF);
        int ev  = ((d[2] & 0xFF) << 8) | (d[3] & 0xFF);
        final int v = d[16] & 0xFF;
        if (svc != SVC_ID) return;
        if (ev == EV_TEMP && v >= 16 && v <= 30) mTemp = v;
        else if (ev == EV_AC)                    mAcOn = v & 1;
        else if (ev == EV_FAN && v <= 5)         mFan = v;
        else if (ev == EV_CC_STATE)              mCcState = v & 1;
        else if (ev == EV_CC_SPD)                mCcSet = v;
        else return;
        final int e = ev;
        mHandler.post(new Runnable() {
            public void run() {
                updateDisplay();
                updateCc();
                tvStatus.setText("SOME/IP RX ev 0x" + Integer.toHexString(e) + "  val=" + v);
            }
        });
    }

    private void updateDisplay() {
        tvTemp.setText(mTemp + "°C");
        tvFan.setText(FAN_ICONS[mFan]);
        if (mAcOn == 1) {
            btnAC.setText("A/C  ON");
            btnAC.setTextColor(Color.parseColor("#00D4FF"));
        } else {
            btnAC.setText("A/C  OFF");
            btnAC.setTextColor(Color.parseColor("#888888"));
        }
    }

    /* Build and send a 1-byte SOME/IP notification event */
    private void send(final int eventId, final byte payload) {
        new Thread(new Runnable() {
            public void run() {
                if (mSocket == null || mSocket.isClosed()) return;
                try {
                    /* SOME/IP header: 16 bytes */
                    ByteBuffer buf = ByteBuffer.allocate(17);
                    buf.order(ByteOrder.BIG_ENDIAN);
                    buf.putShort((short) SVC_ID);           /* service id */
                    buf.putShort((short) eventId);          /* method/event id */
                    buf.putInt(1 + 8);                      /* length (payload + 8-byte fixed tail) */
                    buf.putShort((short) 0x0001);           /* client id */
                    buf.putShort((short) mSession++);       /* session id */
                    buf.put((byte) 0x01);                   /* protocol version */
                    buf.put((byte) 0x01);                   /* interface version */
                    buf.put((byte) 0x02);                   /* message type: NOTIFICATION */
                    buf.put((byte) 0x00);                   /* return code: OK */
                    buf.put(payload);

                    byte[] data = buf.array();
                    InetAddress addr = InetAddress.getByName(MCAST_ADDR);
                    DatagramPacket pkt = new DatagramPacket(data, data.length, addr, MCAST_PORT);
                    mSocket.send(pkt);
                    if (mSink != null) {
                        mSocket.send(new DatagramPacket(data, data.length,
                                InetAddress.getByName(mSink), mSinkPort));
                    }
                    updateStatus("SOME/IP svc 0x" + Integer.toHexString(SVC_ID)
                            + " ev 0x" + Integer.toHexString(eventId)
                            + " → " + MCAST_ADDR + ":" + MCAST_PORT
                            + "  val=" + (payload & 0xFF));
                } catch (Exception e) {
                    updateStatus("TX error: " + e.getMessage());
                }
            }
        }).start();
    }

    private void updateStatus(final String msg) {
        mHandler.post(new Runnable() {
            public void run() { tvStatus.setText(msg); }
        });
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        mRunning = false;
        if (mRx != null) mRx.close();
        mHandler.removeCallbacks(mKeepalive);
        if (mMcastLock != null && mMcastLock.isHeld()) mMcastLock.release();
        if (mSocket != null) mSocket.close();
    }
}
