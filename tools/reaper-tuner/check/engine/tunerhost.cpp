// A small test host for the tuner. It loads a JSFX with ysfx (an open-source JSFX host that compiles the
// script with the EEL2 compiler from WDL, the one REAPER uses, and draws with LICE, REAPER's drawing code),
// and takes commands on stdin, one per line:
//   load <path> | block <frames> | srate <hz> | slider <n> <value> | setvar <name> <value> | getvar <name>
//   process <file of interleaved float64> <channels>
//       prints "A <seconds> <shown Hz> <hop dB> <latest reading Hz> <hops with nothing> [name=value ...]"
//       after each analysis, "TIME max= ana_max= mean= ..." (microseconds per block), and writes the output
//       audio to <file>.out
//   feed <hop_db> <disp> [peak] | feed off   (what the audio side says, set before each drawn frame; the
//                                            input's peak defaults to 10 dB over hop_db)
//   mouse <x> <y> <buttons> <wheel>      (wheel: ysfx counts 512 a unit, REAPER 120 a notch)
//   menu <answer>                        (the item the next gfx_showmenu returns; it prints "MENU x y spec")
//   gfx <w> <h> <scale> <frames> <out.ppm>
//
// Build (Linux; ysfx from https://github.com/JoepVanlier/ysfx with its thirdparty/dr_libs submodule):
//   cmake -S ysfx -B build-ysfx -G Ninja -DCMAKE_BUILD_TYPE=Release -DYSFX_PLUGIN=OFF && cmake --build build-ysfx
//   g++ -O2 -std=gnu++17 -Iysfx/include tunerhost.cpp build-ysfx/libysfx.a -lfreetype -lfontconfig -lpthread -ldl -o tunerhost
#include "ysfx.h"
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>
#include <deque>
#include <sstream>
#include <iostream>
#include <fstream>
#include <thread>
#include <chrono>
#include <algorithm>
#include <cmath>

static void logger(intptr_t, ysfx_log_level level, const char *msg) {
    printf("LOG %s %s\n", ysfx_log_level_string(level), msg);
    fflush(stdout);
}

static std::deque<int> answers;
static int32_t show_menu(void *, const char *spec, int32_t x, int32_t y) {
    printf("MENU %d %d %s\n", x, y, spec);
    int a = 0;
    if (!answers.empty()) { a = answers.front(); answers.pop_front(); }
    return a;
}

int main() {
    ysfx_config_t *cfg = ysfx_config_new();
    ysfx_set_log_reporter(cfg, &logger);
    ysfx_t *fx = ysfx_new(cfg);
    ysfx_config_free(cfg);
    double sr = 48000;
    uint32_t block = 256;
    bool feed = false;
    double feed_db = -200, feed_disp = 0, feed_pk = 0;
    int mx = -100, my = -100, mb = 0;
    double mw = 0;
    std::vector<uint8_t> pix;
    uint32_t gw = 0, gh = 0;
    double gscale = 1;
    std::string line;
    while (std::getline(std::cin, line)) {
        std::istringstream in(line);
        std::string cmd;
        in >> cmd;
        if (cmd == "load") {
            std::string path; std::getline(in >> std::ws, path);
            bool ok = ysfx_load_file(fx, path.c_str(), 0);
            printf("LOADED %d\n", ok);
            ok = ok && ysfx_compile(fx, 0);
            printf("COMPILED %d\n", ok);
            if (ok) {
                printf("NAME %s\nAUTHOR %s\nINPUTS %u OUTPUTS %u METERS %d\n", ysfx_get_name(fx), ysfx_get_author(fx),
                       ysfx_get_num_inputs(fx), ysfx_get_num_outputs(fx), (int)ysfx_wants_meters(fx));
                { const char *tg[32]; uint32_t nt = ysfx_get_tags(fx, tg, 32); for (uint32_t t = 0; t < nt && t < 32; ++t) printf("TAG %s\n", tg[t]); }
                uint32_t dim[2]; if (ysfx_get_gfx_dim(fx, dim)) printf("GFXDIM %u %u\n", dim[0], dim[1]);
                for (uint32_t i = 0; i < 256; ++i) {
                    if (!ysfx_slider_exists(fx, i)) continue;
                    ysfx_slider_range_t r; ysfx_slider_get_range(fx, i, &r);
                    printf("SLIDER %u visible=%d def=%g min=%g max=%g inc=%g name=%s", i + 1, (int)ysfx_slider_is_initially_visible(fx, i),
                           r.def, r.min, r.max, r.inc, ysfx_slider_get_name(fx, i));
                    if (ysfx_slider_is_enum(fx, i)) {
                        const char *names[64]; uint32_t n = ysfx_slider_get_enum_names(fx, i, names, 64);
                        printf(" enum=%u:", n);
                        for (uint32_t k = 0; k < n; ++k) printf("[%s]", names[k]);
                    }
                    printf("\n");
                }
            }
        } else if (cmd == "block") {
            in >> block;
        } else if (cmd == "srate") {
            in >> sr;
            ysfx_set_sample_rate(fx, sr);
            ysfx_set_block_size(fx, block);
            ysfx_init(fx);
            printf("INIT\n");
        } else if (cmd == "slider") {
            int n; double v; in >> n >> v;
            ysfx_slider_set_value(fx, n - 1, v, true);
        } else if (cmd == "setvar") {
            std::string name; double v; in >> name >> v;
            ysfx_real *p = ysfx_find_var(fx, name.c_str());
            if (p) *p = v; else printf("NOVAR %s\n", name.c_str());
        } else if (cmd == "getvar") {
            std::string name; in >> name;
            ysfx_real *p = ysfx_find_var(fx, name.c_str());
            if (p) printf("VAR %s %.17g\n", name.c_str(), *p); else printf("NOVAR %s\n", name.c_str());
        } else if (cmd == "process") {
            std::string path; int nch; in >> path >> nch;
            std::ifstream f(path, std::ios::binary);
            std::vector<double> data((std::istreambuf_iterator<char>(f)), {});
            std::vector<char> raw;
            {
                std::ifstream g(path, std::ios::binary);
                raw.assign((std::istreambuf_iterator<char>(g)), {});
            }
            size_t frames = raw.size() / sizeof(double) / nch;
            const double *src = (const double *)raw.data();
            std::vector<double> out(frames * 2);
            std::vector<double> l(block), r(block), ol(block), orr(block);
            ysfx_real *ana = ysfx_find_var(fx, "ana_count");
            ysfx_real *disp = ysfx_find_var(fx, "disp");
            double seen = ana ? *ana : 0;
            double t_max = 0, t_sum = 0, t_ana_max = 0; size_t nblk = 0; std::vector<double> t_all;
            for (size_t s = 0; s < frames; s += block) {
                uint32_t n = (uint32_t)std::min<size_t>(block, frames - s);
                for (uint32_t i = 0; i < n; ++i) {
                    l[i] = src[(s + i) * nch];
                    r[i] = src[(s + i) * nch + (nch > 1 ? 1 : 0)];
                }
                const double *ins[2] = {l.data(), r.data()};
                double *outs[2] = {ol.data(), orr.data()};
                auto t0 = std::chrono::steady_clock::now();
                ysfx_process_double(fx, ins, outs, 2, 2, n);
                double us = std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - t0).count();
                t_sum += us; ++nblk; if (us > t_max) t_max = us; t_all.push_back(us);
                if (ana && *ana != seen && us > t_ana_max) t_ana_max = us;
                for (uint32_t i = 0; i < n; ++i) { out[(s + i) * 2] = ol[i]; out[(s + i) * 2 + 1] = orr[i]; }
                if (ana && *ana != seen) {
                    seen = *ana;
                    ysfx_real *hd = ysfx_find_var(fx, "hop_db"), *lr = ysfx_find_var(fx, "lastraw"), *ag = ysfx_find_var(fx, "age");
                    printf("A %.6f %.10g %.3f %.6g %.0f", (s + n) / sr, *disp, hd ? *hd : 0, lr ? *lr : 0, ag ? *ag : 0);
                    // optional extra values, if the script has them: precise, cur, dbg1..dbg3
                    const char *extra[] = {"precise", "cur", "dbg1", "dbg2", "dbg3"};
                    for (const char *nm : extra) { ysfx_real *v = ysfx_find_var(fx, nm); if (v) printf(" %s=%.6g", nm, *v); }
                    printf("\n");
                }
            }
            std::ofstream o(path + ".out", std::ios::binary);
            o.write((const char *)out.data(), out.size() * sizeof(double));
            // time per block (microseconds): the slowest, the slowest with an analysis in it, the mean
            std::sort(t_all.begin(), t_all.end());
            auto pct = [&](double q) { return t_all.empty() ? 0.0 : t_all[std::min(t_all.size() - 1, (size_t)(q * t_all.size()))]; };
            printf("TIME max=%.1f ana_max=%.1f mean=%.2f p50=%.1f p99=%.1f p999=%.1f blocks=%zu block=%u\n", t_max, t_ana_max,
                   nblk ? t_sum / nblk : 0.0, pct(0.5), pct(0.99), pct(0.999), nblk, block);
            printf("PROCESSED %zu\n", frames);
        } else if (cmd == "feed") {
            std::string a; in >> a;
            if (a == "off") feed = false;
            else {
                feed = true; feed_db = atof(a.c_str()); in >> feed_disp;
                if (!(in >> feed_pk)) feed_pk = std::pow(10.0, (feed_db + 10) / 20);
            }
        } else if (cmd == "mouse") {
            in >> mx >> my >> mb >> mw;
        } else if (cmd == "menu") {
            int a; in >> a; answers.push_back(a);
        } else if (cmd == "gfx") {
            uint32_t w, h; int frames; std::string outp;
            in >> w >> h >> gscale >> frames >> outp;
            if (w != gw || h != gh) {
                gw = w; gh = h;
                pix.assign((size_t)w * h * 4, 0);
                ysfx_gfx_config_t gc = {};
                gc.pixel_width = w; gc.pixel_height = h; gc.pixel_stride = w * 4;
                gc.pixels = pix.data(); gc.scale_factor = gscale; gc.show_menu = &show_menu;
                ysfx_gfx_setup(fx, &gc);
            }
            ysfx_gfx_set_window_state(fx, true, true, true);
            ysfx_real *ana = ysfx_find_var(fx, "ana_count");
            ysfx_real *hop = ysfx_find_var(fx, "hop_db");
            ysfx_real *disp = ysfx_find_var(fx, "disp");
            ysfx_real *hpk = ysfx_find_var(fx, "hop_pk");
            for (int i = 0; i < frames; ++i) {
                if (feed) { *ana += 1; *hop = feed_db; *disp = feed_disp; if (hpk) *hpk = feed_pk; }
                // the mouse button goes down only on the last frame (a click)
                ysfx_gfx_update_mouse(fx, 0, mx, my, i == frames - 1 ? mb : 0, i == frames - 1 ? mw : 0, 0);
                ysfx_gfx_run(fx);
                if (i + 1 < frames) std::this_thread::sleep_for(std::chrono::milliseconds(33));
            }
            ysfx_gfx_update_mouse(fx, 0, mx, my, 0, 0, 0);
            mb = 0; mw = 0;
            FILE *o = fopen(outp.c_str(), "wb");
            fprintf(o, "P6\n%u %u\n255\n", w, h);
            for (size_t p = 0; p < (size_t)w * h; ++p) {
                uint8_t px[3] = {pix[p * 4 + 2], pix[p * 4 + 1], pix[p * 4 + 0]};
                fwrite(px, 1, 3, o);
            }
            fclose(o);
            printf("GFX %s\n", outp.c_str());
        } else if (cmd == "quit") {
            break;
        }
        printf("OK %s\n", cmd.c_str());
        fflush(stdout);
    }
    ysfx_free(fx);
    return 0;
}
