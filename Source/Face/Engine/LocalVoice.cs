// Offline Windows speech rendering. Plain text in, local PCM plus a separate
// machine-readable event transcript out. This never opens an audio device.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Speech.AudioFormat;
using System.Speech.Synthesis;
using System.Text;
using System.Web.Script.Serialization;

internal static class LocalVoice
{
    private static readonly JavaScriptSerializer Json = new JavaScriptSerializer { MaxJsonLength = 16777216 };
    private static void Write(object value) { Console.WriteLine(Json.Serialize(value)); }
    [STAThread]
    private static int Main(string[] args)
    {
        Console.OutputEncoding = new UTF8Encoding(false);
        try
        {
            using (SpeechSynthesizer speech = new SpeechSynthesizer())
            {
                speech.SetOutputToNull();
                var available = speech.GetInstalledVoices().Where(v => v.Enabled).Select(v => v.VoiceInfo).ToList();
                if (args.Length == 1 && args[0] == "list")
                {
                    Write(available.Select(v => new { name = v.Name, culture = v.Culture.Name, gender = v.Gender.ToString() }).ToList());
                    return 0;
                }
                if (args.Length != 5 || args[0] != "speak") throw new ArgumentException("Choose a voice, speed, transcript and a new WAV file.");
                int rate = Int32.Parse(args[2], CultureInfo.InvariantCulture);
                if (rate < -10 || rate > 10) throw new ArgumentException("Choose a Windows speech rate from -10 to 10.");
                if (args[1] != "-")
                {
                    var selected = available.FirstOrDefault(v => String.Equals(v.Name, args[1], StringComparison.Ordinal));
                    if (selected == null) throw new InvalidOperationException("This voice is no longer available. Choose another installed voice.");
                    speech.SelectVoice(selected.Name);
                }
                string text = File.ReadAllText(args[3], Encoding.UTF8);
                if (String.IsNullOrWhiteSpace(text) || text.Length > 8192) throw new ArgumentException("Use up to 8,192 characters for one spoken take.");
                if (!String.Equals(Path.GetExtension(args[4]), ".wav", StringComparison.OrdinalIgnoreCase)) throw new ArgumentException("Expected WAV output.");
                var sounds = new List<object>();
                var lips = new List<object>();
                var words = new List<object>();
                speech.VisemeReached += (s, e) => lips.Add(new {
                    start = e.AudioPosition.TotalSeconds, duration = e.Duration.TotalSeconds,
                    id = e.Viseme, next = e.NextViseme, stress = e.Emphasis.ToString()
                });
                speech.PhonemeReached += (s, e) => sounds.Add(new {
                    start = e.AudioPosition.TotalSeconds, duration = e.Duration.TotalSeconds,
                    phone = e.Phoneme, next = e.NextPhoneme, stress = e.Emphasis.ToString()
                });
                speech.SpeakProgress += (s, e) => words.Add(new {
                    start = e.AudioPosition.TotalSeconds, text = e.Text, character = e.CharacterPosition, count = e.CharacterCount
                });
                using (var stream = new FileStream(args[4], FileMode.CreateNew, FileAccess.ReadWrite, FileShare.None))
                {
                    speech.Rate = rate;
                    // Specify the clock as well as the PCM format. Several
                    // installed voices otherwise give marker times on a
                    // 16 kHz clock for a 22.05 kHz wave.
                    const int frequency = 16000;
                    stream.Write(new byte[44], 0, 44);
                    speech.SetOutputToAudioStream(stream, new SpeechAudioFormatInfo(frequency, AudioBitsPerSample.Sixteen, AudioChannel.Mono));
                    speech.Speak(text);
                    speech.SetOutputToNull();
                    int length = (int)(stream.Length - 44);
                    stream.Position = 0;
                    using (BinaryWriter riff = new BinaryWriter(stream, Encoding.ASCII, true))
                    {
                        riff.Write(Encoding.ASCII.GetBytes("RIFF"));
                        riff.Write(length + 36);
                        riff.Write(Encoding.ASCII.GetBytes("WAVEfmt "));
                        riff.Write(16); riff.Write((short)1); riff.Write((short)1);
                        riff.Write(frequency); riff.Write(2 * frequency);
                        riff.Write((short)2); riff.Write((short)16);
                        riff.Write(Encoding.ASCII.GetBytes("data"));
                        riff.Write(length);
                    }
                }
                Write(new { voice = speech.Voice.Name, culture = speech.Voice.Culture.Name, rate = rate,
                            text = text, words = words, visemes = lips, phonemes = sounds });
            }
            return 0;
        }
        catch (Exception error)
        {
            Console.Error.WriteLine(error.GetBaseException().Message);
            return 2;
        }
    }
}
